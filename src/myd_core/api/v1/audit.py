from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from myd_core.database.models import AuditEvent, Principal
from myd_core.database.session import get_db
from myd_core.identity.security import require_role

router = APIRouter()


@router.get("/events")
def list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    db: Session = Depends(get_db),
    owner: Principal = Depends(require_role("owner")),
):
    statement = select(AuditEvent).where(AuditEvent.tenant_id == owner.tenant_id)
    if cursor:
        statement = statement.where(AuditEvent.id > cursor)
    rows = db.scalars(statement.order_by(AuditEvent.id).limit(limit + 1)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": [
            {
                "id": event.id,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "metadata": event.event_metadata,
                "actor_principal_id": event.actor_principal_id,
                "created_at": event.created_at.isoformat(),
            }
            for event in items
        ],
        "next_cursor": items[-1].id if has_more and items else None,
    }
