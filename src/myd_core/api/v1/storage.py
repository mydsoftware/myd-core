import hashlib
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.core.audit import record_audit
from myd_core.core.idempotency import record_response, replay_if_present
from myd_core.core.settings import get_settings
from myd_core.database.models import Principal, StorageObject
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate

router = APIRouter()


@router.post("/objects", status_code=201)
async def upload_object(
    file: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    settings = get_settings()
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="File exceeds configured size limit")
    digest = hashlib.sha256(data).hexdigest()
    media_type = file.content_type or "application/octet-stream"
    request_data = {"content_hash": digest, "size": len(data), "media_type": media_type}
    replay = replay_if_present(db, principal.tenant_id, idempotency_key, request_data)
    if replay is not None:
        return replay

    object_id = str(uuid4())
    tenant_dir = settings.storage_root / principal.tenant_id
    tenant_dir.mkdir(parents=True, exist_ok=True)
    destination = tenant_dir / digest
    if not destination.exists():
        destination.write_bytes(data)
    row = StorageObject(
        id=object_id,
        tenant_id=principal.tenant_id,
        content_hash=digest,
        size=len(data),
        media_type=media_type,
        storage_key=digest,
        created_by=principal.id,
    )
    db.add(row)
    record_audit(
        db,
        principal.tenant_id,
        principal.id,
        "storage.uploaded",
        "storage_object",
        row.id,
        {"content_hash": digest, "size": len(data), "media_type": media_type},
    )
    response = {
        "id": row.id,
        "content_hash": row.content_hash,
        "size": row.size,
        "media_type": row.media_type,
    }
    record_response(db, principal.tenant_id, idempotency_key, request_data, 201, response)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Idempotency-Key already used") from None
    return response


@router.get("/objects/{object_id}")
def download_object(
    object_id: str,
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    row = db.scalar(
        select(StorageObject).where(
            StorageObject.id == object_id,
            StorageObject.tenant_id == principal.tenant_id,
            StorageObject.deleted.is_(False),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Object not found")
    path = get_settings().storage_root / principal.tenant_id / row.storage_key
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row.content_hash:
        raise HTTPException(status_code=500, detail="Stored object integrity check failed")
    return FileResponse(path, media_type=row.media_type, filename=row.id)


@router.delete("/objects/{object_id}", status_code=204)
def delete_object(
    object_id: str,
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    row = db.scalar(select(StorageObject).where(StorageObject.id == object_id, StorageObject.tenant_id == principal.tenant_id, StorageObject.deleted.is_(False)))
    if row is None:
        raise HTTPException(status_code=404, detail="Object not found")
    row.deleted = True
    record_audit(
        db,
        principal.tenant_id,
        principal.id,
        "storage.deleted",
        "storage_object",
        row.id,
        {"content_hash": row.content_hash},
    )
    db.commit()
