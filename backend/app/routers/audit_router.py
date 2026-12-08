"""Append-only Audit History endpoints."""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import ROLE_KYC_EXECUTIVE, get_current_user
from ..database import get_db
from ..models import AuditLog, Document, User
from ..services.masking import mask_field_value, redact_sensitive_text_for_log

router = APIRouter(prefix="/api/audit", tags=["Audit"])


def _serialize_audit(row: AuditLog) -> dict:
    return {
        "id": row.id,
        "audit_id": row.audit_id,
        "document_id": row.document.document_id if row.document else str(row.document_id),
        "field_name": row.field_name,
        "previous_value": mask_field_value(row.field_name or "", row.previous_value),
        "updated_value": mask_field_value(row.field_name or "", row.updated_value),
        "reviewer": row.reviewer_name,
        "reviewer_role": row.reviewer_role,
        "action_performed": row.action_performed,
        "correction_reason": redact_sensitive_text_for_log(row.correction_reason or ""),
        "timestamp": row.timestamp,
    }


@router.get("")
def list_audit_logs(
    search: Optional[str] = None,
    document_id: Optional[str] = None,
    reviewer: Optional[str] = None,
    field_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(AuditLog).join(Document).order_by(AuditLog.timestamp.desc())

    # KYC Executive sees audit history for documents they uploaded or touched; Senior Checker sees all
    if current_user.role == ROLE_KYC_EXECUTIVE:
        q = q.filter(
            (Document.uploaded_by_id == current_user.id)
            | (AuditLog.reviewer_id == current_user.id)
        )

    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (AuditLog.audit_id.ilike(term))
            | (Document.document_id.ilike(term))
            | (AuditLog.reviewer_name.ilike(term))
            | (AuditLog.action_performed.ilike(term))
            | (AuditLog.correction_reason.ilike(term))
        )
    if document_id:
        q = q.filter(Document.document_id == document_id.strip())
    if reviewer:
        q = q.filter(AuditLog.reviewer_name.ilike(f"%{reviewer.strip()}%"))
    if field_name and field_name.lower() != "all":
        q = q.filter(AuditLog.field_name == field_name.strip())
    if start_date:
        try:
            q = q.filter(AuditLog.timestamp >= datetime.fromisoformat(start_date))
        except ValueError:
            pass
    if end_date:
        try:
            q = q.filter(AuditLog.timestamp < datetime.fromisoformat(end_date) + timedelta(days=1))
        except ValueError:
            pass

    rows = q.limit(limit).all()
    return {"items": [_serialize_audit(r) for r in rows], "total": len(rows)}


@router.get("/{document_id}")
def get_document_audit(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    rows = (
        db.query(AuditLog)
        .filter(AuditLog.document_id == doc.id)
        .order_by(AuditLog.timestamp.desc())
        .all()
    )
    return {"items": [_serialize_audit(r) for r in rows], "total": len(rows)}
