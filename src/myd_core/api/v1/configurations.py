from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from typing import Any, cast
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.database.models import Configuration, Principal, Project
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate

router = APIRouter()


class ConfigPut(BaseModel):
    scope: str = Field(pattern="^(tenant|project)$")
    scope_id: str = ""
    value: object | None = None
    is_secret: bool = False
    secret_ref: str | None = None


@router.put("/{key}")
def put_config(key: str, payload: ConfigPut, if_match: str | None = Header(default=None), db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    if payload.is_secret and (not payload.secret_ref or payload.value is not None):
        raise HTTPException(status_code=422, detail="Secret values must be stored externally; provide secret_ref only")
    if not payload.is_secret and payload.secret_ref is not None:
        raise HTTPException(status_code=422, detail="secret_ref is valid only for secret configuration")
    if payload.scope == "tenant":
        scope_id = principal.tenant_id
    else:
        project = db.scalar(select(Project).where(Project.id == payload.scope_id, Project.tenant_id == principal.tenant_id, Project.deleted.is_(False)))
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        scope_id = project.id
    row = db.scalar(select(Configuration).where(Configuration.tenant_id == principal.tenant_id, Configuration.scope == payload.scope, Configuration.scope_id == scope_id, Configuration.key == key))
    expected = int(if_match.strip('"')) if if_match else None
    if row is None:
        if expected not in (None, 0):
            raise HTTPException(status_code=412, detail="Configuration version mismatch")
        row = Configuration(tenant_id=principal.tenant_id, scope=payload.scope, scope_id=scope_id, key=key, value_json=payload.value, is_secret=payload.is_secret, secret_ref=payload.secret_ref, version=1)
        db.add(row)
    else:
        if expected is None:
            raise HTTPException(status_code=412, detail="If-Match with current version is required")
        result = cast(CursorResult[Any], db.execute(
            update(Configuration)
            .where(Configuration.id == row.id, Configuration.version == expected)
            .values(
                value_json=payload.value,
                is_secret=payload.is_secret,
                secret_ref=payload.secret_ref,
                version=Configuration.version + 1,
                updated_at=datetime.now(timezone.utc),
            )
        ))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=412, detail="Configuration version mismatch")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Concurrent configuration update") from None
    db.refresh(row)
    return {"key": row.key, "scope": row.scope, "scope_id": row.scope_id, "value": None if row.is_secret else row.value_json, "is_secret": row.is_secret, "secret_ref": row.secret_ref, "version": row.version}


@router.get("/{key}")
def get_config(key: str, scope: str = "tenant", scope_id: str = "", db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    if scope not in {"tenant", "project"}:
        raise HTTPException(status_code=422, detail="Unsupported scope")
    if scope == "tenant":
        resolved_scope_id = principal.tenant_id
    else:
        project = db.scalar(select(Project).where(Project.id == scope_id, Project.tenant_id == principal.tenant_id, Project.deleted.is_(False)))
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        resolved_scope_id = project.id
    row = db.scalar(select(Configuration).where(Configuration.tenant_id == principal.tenant_id, Configuration.scope == scope, Configuration.scope_id == resolved_scope_id, Configuration.key == key))
    if row is None:
        raise HTTPException(status_code=404, detail="Configuration not found")
    return {"key": row.key, "scope": row.scope, "scope_id": row.scope_id, "value": None if row.is_secret else row.value_json, "is_secret": row.is_secret, "secret_ref": row.secret_ref, "version": row.version}
