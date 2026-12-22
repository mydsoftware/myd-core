import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.core.audit import record_audit
from myd_core.core.idempotency import record_response, replay_if_present
from myd_core.database.models import ModuleRecord, Principal
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate

router = APIRouter()


class ModuleCreate(BaseModel):
    module_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,119}$")
    name: str = Field(min_length=1, max_length=160)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+([+-][0-9A-Za-z.-]+)?$")
    publisher: str = Field(min_length=1, max_length=160)
    license: str = Field(min_length=1, max_length=80)
    api_compatibility: str
    schema_version: int = Field(ge=1)
    capabilities: list[str] = Field(default_factory=list)
    dependencies: dict[str, str] = Field(default_factory=dict)


@router.post("", status_code=201)
def register_module(
    payload: ModuleCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    manifest = payload.model_dump()
    replay = replay_if_present(db, principal.tenant_id, idempotency_key, manifest)
    if replay is not None:
        return replay
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    row = ModuleRecord(
        module_id=payload.module_id,
        name=payload.name,
        version=payload.version,
        publisher=payload.publisher,
        license_name=payload.license,
        manifest_json=manifest,
        manifest_hash=hashlib.sha256(encoded).hexdigest(),
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        principal.tenant_id,
        principal.id,
        "module.registered",
        "module",
        row.id,
        {"module_id": row.module_id, "version": row.version, "manifest_hash": row.manifest_hash},
    )
    response = {
        "id": row.id,
        "module_id": row.module_id,
        "version": row.version,
        "manifest_hash": row.manifest_hash,
        "status": row.status,
    }
    record_response(db, principal.tenant_id, idempotency_key, manifest, 201, response)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Module version or idempotency key already registered") from None
    return response


@router.get("")
def list_modules(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    db: Session = Depends(get_db),
    _: Principal = Depends(authenticate),
):
    statement = select(ModuleRecord)
    if cursor:
        statement = statement.where(ModuleRecord.id > cursor)
    rows = db.scalars(statement.order_by(ModuleRecord.id).limit(limit + 1)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": [
            {
                "id": module.id,
                "module_id": module.module_id,
                "name": module.name,
                "version": module.version,
                "status": module.status,
                "manifest_hash": module.manifest_hash,
            }
            for module in items
        ],
        "next_cursor": items[-1].id if has_more and items else None,
    }
