import hashlib
import json

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from myd_core.database.models import IdempotencyRecord


def request_fingerprint(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def replay_if_present(
    db: Session,
    tenant_id: str,
    key: str | None,
    payload: object,
):
    if key is None:
        return None
    if not 8 <= len(key) <= 128:
        raise HTTPException(status_code=422, detail="Idempotency-Key must contain 8 to 128 characters")
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.tenant_id == tenant_id,
            IdempotencyRecord.key == key,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_fingerprint(payload):
        raise HTTPException(status_code=409, detail="Idempotency-Key was already used for a different request")
    return JSONResponse(status_code=record.status_code, content=record.response_json)


def record_response(
    db: Session,
    tenant_id: str,
    key: str | None,
    payload: object,
    status_code: int,
    response: dict,
) -> None:
    if key is None:
        return
    db.add(
        IdempotencyRecord(
            tenant_id=tenant_id,
            key=key,
            request_hash=request_fingerprint(payload),
            status_code=status_code,
            response_json=response,
        )
    )
