import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from hmac import compare_digest

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from myd_core.core.settings import get_settings
from myd_core.database.models import Principal, SessionRecord
from myd_core.database.session import get_db

bearer = HTTPBearer(auto_error=False)


def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(db: Session, tenant_id: str, principal_id: str) -> str:
    token = secrets.token_urlsafe(48)
    record = SessionRecord(
        tenant_id=tenant_id,
        principal_id=principal_id,
        token_hash=digest_token(token),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=get_settings().token_ttl_seconds),
    )
    db.add(record)
    db.commit()
    return token


def authenticate(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required")
    record = db.scalar(
        select(SessionRecord).where(
            SessionRecord.token_hash == digest_token(credentials.credentials),
            SessionRecord.revoked.is_(False),
        )
    )
    now = datetime.now(timezone.utc)
    if record is None or record.expires_at.replace(tzinfo=timezone.utc) <= now:
        raise HTTPException(status_code=401, detail="Invalid or expired credential")
    principal = db.get(Principal, record.principal_id)
    if principal is None or principal.status != "active" or principal.tenant_id != record.tenant_id:
        raise HTTPException(status_code=401, detail="Invalid principal")
    return principal


def verify_bootstrap(candidate: str) -> bool:
    configured = get_settings().bootstrap_token.get_secret_value()
    return bool(configured) and compare_digest(candidate, configured)
