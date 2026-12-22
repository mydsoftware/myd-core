from datetime import UTC, datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.core.audit import record_audit
from myd_core.core.idempotency import record_response, replay_if_present
from myd_core.core.ids import SYSTEM_TENANT_ID
from myd_core.database.models import Configuration, Principal, Project
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate, verify_system_token

router = APIRouter()


class ConfigPut(BaseModel):
    scope: str = Field(pattern="^(system|tenant|project)$")
    scope_id: str = ""
    value: object | None = None
    is_secret: bool = False
    secret_ref: str | None = None


def _serialize(row: Configuration, source_scope: str) -> dict:
    return {
        "key": row.key,
        "scope": row.scope,
        "source_scope": source_scope,
        "scope_id": row.scope_id,
        "value": None if row.is_secret else row.value_json,
        "is_secret": row.is_secret,
        "secret_ref": row.secret_ref,
        "version": row.version,
    }


@router.put("/{key}")
def put_config(
    key: str,
    payload: ConfigPut,
    if_match: str | None = Header(default=None),
    x_myd_system_token: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    if payload.is_secret and (not payload.secret_ref or payload.value is not None):
        raise HTTPException(
            status_code=422,
            detail="Secret values must be stored externally; provide secret_ref only",
        )
    if not payload.is_secret and payload.secret_ref is not None:
        raise HTTPException(
            status_code=422,
            detail="secret_ref is valid only for secret configuration",
        )

    if payload.scope == "system":
        if not x_myd_system_token or not verify_system_token(x_myd_system_token):
            raise HTTPException(status_code=403, detail="System configuration credential required")
        tenant_id = SYSTEM_TENANT_ID
        scope_id = ""
    elif payload.scope == "tenant":
        tenant_id = principal.tenant_id
        scope_id = principal.tenant_id
    else:
        project = db.scalar(
            select(Project).where(
                Project.id == payload.scope_id,
                Project.tenant_id == principal.tenant_id,
                Project.deleted.is_(False),
            )
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        tenant_id = principal.tenant_id
        scope_id = project.id

    request_data = {
        "scope": payload.scope,
        "scope_id": scope_id,
        "value": payload.value,
        "is_secret": payload.is_secret,
        "secret_ref": payload.secret_ref,
        "if_match": if_match,
    }
    replay = replay_if_present(db, tenant_id, idempotency_key, request_data)
    if replay is not None:
        return replay

    row = db.scalar(
        select(Configuration).where(
            Configuration.tenant_id == tenant_id,
            Configuration.scope == payload.scope,
            Configuration.scope_id == scope_id,
            Configuration.key == key,
        )
    )
    expected = None
    if if_match is not None:
        try:
            expected = int(if_match.strip('"'))
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="If-Match must contain an integer version",
            ) from None

    if row is None:
        if expected not in (None, 0):
            raise HTTPException(status_code=412, detail="Configuration version mismatch")
        row = Configuration(
            tenant_id=tenant_id,
            scope=payload.scope,
            scope_id=scope_id,
            key=key,
            value_json=payload.value,
            is_secret=payload.is_secret,
            secret_ref=payload.secret_ref,
            version=1,
        )
        db.add(row)
    else:
        if expected is None:
            raise HTTPException(
                status_code=412,
                detail="If-Match with current version is required",
            )
        result = cast(
            CursorResult[Any],
            db.execute(
                update(Configuration)
                .where(Configuration.id == row.id, Configuration.version == expected)
                .values(
                    value_json=payload.value,
                    is_secret=payload.is_secret,
                    secret_ref=payload.secret_ref,
                    version=Configuration.version + 1,
                    updated_at=datetime.now(UTC),
                )
            ),
        )
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=412, detail="Configuration version mismatch")

    db.flush()
    record_audit(
        db,
        tenant_id,
        principal.id,
        "configuration.updated",
        "configuration",
        row.id if row.id else key,
        {"key": key, "scope": payload.scope, "version": row.version, "is_secret": row.is_secret},
    )
    response = _serialize(row, payload.scope)
    record_response(db, tenant_id, idempotency_key, request_data, 200, response)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Concurrent configuration update") from None
    db.refresh(row)
    return _serialize(row, payload.scope)


@router.get("/{key}")
def get_config(
    key: str,
    scope: str = "tenant",
    scope_id: str = "",
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    if scope == "system":
        candidates = [(SYSTEM_TENANT_ID, "system", "system")]
    elif scope == "tenant":
        candidates = [
            (principal.tenant_id, "tenant", "tenant"),
            (SYSTEM_TENANT_ID, "system", "system"),
        ]
    elif scope == "project":
        project = db.scalar(
            select(Project).where(
                Project.id == scope_id,
                Project.tenant_id == principal.tenant_id,
                Project.deleted.is_(False),
            )
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        candidates = [
            (principal.tenant_id, "project", "project"),
            (principal.tenant_id, "tenant", "tenant"),
            (SYSTEM_TENANT_ID, "system", "system"),
        ]
    else:
        raise HTTPException(status_code=422, detail="Unsupported scope")

    for tenant_id, candidate_scope, source_scope in candidates:
        candidate_scope_id = (
            scope_id if candidate_scope == "project" else
            principal.tenant_id if candidate_scope == "tenant" else ""
        )
        row = db.scalar(
            select(Configuration).where(
                Configuration.tenant_id == tenant_id,
                Configuration.scope == candidate_scope,
                Configuration.scope_id == candidate_scope_id,
                Configuration.key == key,
            )
        )
        if row is not None:
            return _serialize(row, source_scope)
    raise HTTPException(status_code=404, detail="Configuration not found")
