"""Append-only audit logging service for VeriKYC."""
import secrets
from typing import Optional
from sqlalchemy.orm import Session

from ..auth import ROLE_LABELS
from ..models import AuditLog, User
from .masking import mask_field_value, redact_sensitive_text_for_log


def generate_audit_id(db: Session) -> str:
    count = db.query(AuditLog).count() + 1
    suffix = secrets.token_hex(2).upper()
    return f"AUD-{count:05d}-{suffix}"


def record_audit_event(
    db: Session,
    *,
    document_db_id: int,
    user: User,
    action_performed: str,
    field_name: Optional[str] = None,
    previous_value: Optional[str] = None,
    updated_value: Optional[str] = None,
    correction_reason: Optional[str] = None,
    mask_sensitive: bool = True,
) -> AuditLog:
    """Persist an immutable audit log entry linked to a document."""
    safe_prev = mask_field_value(field_name or "", previous_value, mask_sensitive=mask_sensitive)
    safe_curr = mask_field_value(field_name or "", updated_value, mask_sensitive=mask_sensitive)

    entry = AuditLog(
        audit_id=generate_audit_id(db),
        document_id=document_db_id,
        field_name=field_name,
        previous_value=safe_prev,
        updated_value=safe_curr,
        reviewer_id=user.id,
        reviewer_name=user.full_name,
        reviewer_role=ROLE_LABELS.get(user.role, user.role),
        action_performed=action_performed,
        correction_reason=redact_sensitive_text_for_log(correction_reason) if correction_reason else None,
    )
    db.add(entry)
    return entry
