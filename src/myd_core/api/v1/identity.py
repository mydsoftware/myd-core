from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from myd_core.database.models import Principal, Tenant
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate, issue_token, verify_bootstrap

router = APIRouter()


class BootstrapRequest(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=160)
    principal_name: str = Field(min_length=2, max_length=160)


@router.post("/bootstrap", status_code=201)
def bootstrap(
    payload: BootstrapRequest,
    x_myd_bootstrap_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not x_myd_bootstrap_token or not verify_bootstrap(x_myd_bootstrap_token):
        raise HTTPException(status_code=403, detail="Bootstrap is disabled or token is invalid")
    if db.query(Tenant).count() != 0:
        raise HTTPException(status_code=409, detail="Bootstrap has already been completed")
    tenant = Tenant(name=payload.tenant_name)
    db.add(tenant)
    db.flush()
    principal = Principal(tenant_id=tenant.id, display_name=payload.principal_name)
    db.add(principal)
    db.commit()
    db.refresh(tenant)
    db.refresh(principal)
    token = issue_token(db, tenant.id, principal.id)
    return {"tenant_id": tenant.id, "principal_id": principal.id, "access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(principal: Principal = Depends(authenticate)):
    return {"id": principal.id, "tenant_id": principal.tenant_id, "display_name": principal.display_name, "type": principal.principal_type}
