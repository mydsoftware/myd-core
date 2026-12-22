from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.core.audit import record_audit
from myd_core.core.idempotency import record_response, replay_if_present
from myd_core.core.ids import SYSTEM_TENANT_ID
from myd_core.database.models import Principal, PrincipalRole, Role, SessionRecord, Tenant
from myd_core.database.session import get_db
from myd_core.identity.security import (
    authenticate,
    bearer,
    digest_token,
    issue_token,
    require_role,
    verify_bootstrap,
)

router = APIRouter()


class BootstrapRequest(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=160)
    principal_name: str = Field(min_length=2, max_length=160)


class PrincipalCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=160)


class PrincipalPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    status: str | None = Field(default=None, pattern="^(active|suspended)$")


@router.post("/bootstrap", status_code=201)
def bootstrap(
    payload: BootstrapRequest,
    x_myd_bootstrap_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not x_myd_bootstrap_token or not verify_bootstrap(x_myd_bootstrap_token):
        raise HTTPException(status_code=403, detail="Bootstrap is disabled or token is invalid")
    if db.query(Tenant).filter(Tenant.id != SYSTEM_TENANT_ID).count() != 0:
        raise HTTPException(status_code=409, detail="Bootstrap has already been completed")
    tenant = Tenant(name=payload.tenant_name)
    db.add(tenant)
    db.flush()
    principal = Principal(tenant_id=tenant.id, display_name=payload.principal_name)
    owner_role = Role(tenant_id=tenant.id, name="owner", description="Tenant administrator")
    member_role = Role(tenant_id=tenant.id, name="member", description="Standard tenant member")
    db.add_all([principal, owner_role, member_role])
    db.flush()
    db.add(PrincipalRole(tenant_id=tenant.id, principal_id=principal.id, role_id=owner_role.id))
    db.commit()
    db.refresh(tenant)
    db.refresh(principal)
    token = issue_token(db, tenant.id, principal.id)
    return {
        "tenant_id": tenant.id,
        "principal_id": principal.id,
        "access_token": token,
        "token_type": "bearer",
    }


@router.get("/me")
def me(principal: Principal = Depends(authenticate)):
    return {
        "id": principal.id,
        "tenant_id": principal.tenant_id,
        "display_name": principal.display_name,
        "type": principal.principal_type,
    }


@router.get("/principals")
def list_principals(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    statement = select(Principal).where(Principal.tenant_id == owner.tenant_id)
    if cursor:
        statement = statement.where(Principal.id > cursor)
    rows = db.scalars(statement.order_by(Principal.id).limit(limit + 1)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": [
            {
                "id": row.id,
                "display_name": row.display_name,
                "type": row.principal_type,
                "status": row.status,
            }
            for row in items
        ],
        "next_cursor": items[-1].id if has_more and items else None,
    }


@router.post("/principals", status_code=201)
def create_principal(
    payload: PrincipalCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    request_data = payload.model_dump()
    replay = replay_if_present(db, owner.tenant_id, idempotency_key, request_data)
    if replay is not None:
        return replay
    member_role = db.scalar(
        select(Role).where(Role.tenant_id == owner.tenant_id, Role.name == "member")
    )
    if member_role is None:
        raise HTTPException(status_code=500, detail="Tenant member role is not configured")
    principal = Principal(tenant_id=owner.tenant_id, display_name=payload.display_name)
    db.add(principal)
    db.flush()
    db.add(
        PrincipalRole(
            tenant_id=owner.tenant_id,
            principal_id=principal.id,
            role_id=member_role.id,
        )
    )
    record_audit(db, owner.tenant_id, owner.id, "principal.created", "principal", principal.id, {"display_name": principal.display_name})
    response = {
        "id": principal.id,
        "display_name": principal.display_name,
        "status": principal.status,
    }
    record_response(db, owner.tenant_id, idempotency_key, request_data, 201, response)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Idempotency-Key already used") from None
    return response


@router.get("/principals/{principal_id}")
def get_principal(
    principal_id: str,
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    principal = db.scalar(
        select(Principal).where(
            Principal.id == principal_id,
            Principal.tenant_id == owner.tenant_id,
        )
    )
    if principal is None:
        raise HTTPException(status_code=404, detail="Principal not found")
    return {
        "id": principal.id,
        "display_name": principal.display_name,
        "type": principal.principal_type,
        "status": principal.status,
    }


@router.patch("/principals/{principal_id}")
def patch_principal(
    principal_id: str,
    payload: PrincipalPatch,
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    principal = db.scalar(
        select(Principal).where(
            Principal.id == principal_id,
            Principal.tenant_id == owner.tenant_id,
        )
    )
    if principal is None:
        raise HTTPException(status_code=404, detail="Principal not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(principal, key, value)
    db.commit()
    return {"id": principal.id, "display_name": principal.display_name, "status": principal.status}


@router.post("/principals/{principal_id}/sessions", status_code=201)
def issue_principal_session(
    principal_id: str,
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    principal = db.scalar(
        select(Principal).where(
            Principal.id == principal_id,
            Principal.tenant_id == owner.tenant_id,
            Principal.status == "active",
        )
    )
    if principal is None:
        raise HTTPException(status_code=404, detail="Principal not found")
    token = issue_token(db, owner.tenant_id, principal.id)
    return {"access_token": token, "token_type": "bearer", "principal_id": principal.id}


@router.post("/sessions/revoke", status_code=204)
def revoke_current_session(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    record = db.scalar(
        select(SessionRecord).where(
            SessionRecord.token_hash == digest_token(credentials.credentials),
            SessionRecord.principal_id == principal.id,
            SessionRecord.revoked.is_(False),
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found")
    record.revoked = True
    record_audit(db, principal.tenant_id, principal.id, "session.revoked", "session", record.id)
    db.commit()
