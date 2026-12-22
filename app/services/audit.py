from sqlalchemy.orm import Session
from app.models import AuditEvent


def log_audit(
    db: Session,
    *,
    actor_id: str | None,
    action: str,
    document_id: str | None = None,
    details: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_id=actor_id,
        action=action,
        document_id=document_id,
        details_json=details or {},
    )
    db.add(event)
    return event
