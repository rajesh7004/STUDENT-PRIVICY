"""Audit event persistence helpers."""

from sqlalchemy.orm import Session

from ..models import AuditLog, User


def record_event(db: Session, user: User, action: str, details: str = "") -> None:
    """Persist an event before returning a successful protected response."""
    db.add(AuditLog(user_id=user.id, action=action, details=details[:500]))
    db.commit()
