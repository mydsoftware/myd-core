from sqlalchemy.orm import Session

from myd_core.database.models import AuditEvent


def record_audit(
    db: Session,
    tenant_id: str,
    actor_principal_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str,
    metadata: dict | None = None,
) -> None:
    db.add(
        AuditEvent(
            tenant_id=tenant_id,
            actor_principal_id=actor_principal_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            event_metadata=metadata or {},
        )
    )
