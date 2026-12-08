"""Human Review Queue, Correction, Approval, and Escalation endpoints."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import (
    ROLE_KYC_EXECUTIVE,
    ROLE_SENIOR_CHECKER,
    get_current_user,
    require_roles,
)
from ..config import DEFAULT_CONFIDENCE_THRESHOLD
from ..database import get_db
from ..models import (
    Correction,
    Document,
    ExtractedField,
    ReviewTask,
    User,
    ValidationResult,
    utcnow,
)
from ..schemas import CorrectionRequest, DecisionRequest
from ..services.audit_service import record_audit_event
from ..services.pipeline import get_setting_float
from ..services.serializers import serialize_document_detail
from ..services.validation import run_validation_engine

router = APIRouter(prefix="/api/reviews", tags=["Reviews"])

EXECUTIVE_PERMITTED_FIELDS = {"full_name", "date_of_birth", "document_date", "address"}


def _serialize_review_task(rt: ReviewTask) -> dict:
    doc = rt.document
    return {
        "id": rt.id,
        "document_id": doc.document_id,
        "application_id": doc.application_id,
        "document_type": doc.document_type,
        "upload_date": doc.uploaded_at,
        "flagged_fields": [f for f in (rt.flagged_fields or "").split(",") if f],
        "review_reason": rt.review_reason,
        "review_category": rt.review_category,
        "priority": rt.priority,
        "assigned_reviewer": rt.assigned_reviewer.full_name if rt.assigned_reviewer else None,
        "review_status": rt.status,
        "validation_status": doc.validation_status,
        "is_demo": bool(doc.is_demo),
        "demo_case_label": doc.demo_case_label,
    }


@router.get("")
def list_review_queue(
    filter_by: str = "all",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(ReviewTask).join(Document).order_by(ReviewTask.created_at.desc())
    f = (filter_by or "all").lower().strip()

    if f == "pending":
        q = q.filter(ReviewTask.status.in_(["pending", "in_review", "returned"]))
    elif f == "high_priority":
        q = q.filter(ReviewTask.priority == "High", ReviewTask.status != "approved")
    elif f == "low_confidence":
        q = q.filter(ReviewTask.review_category.in_(["low_confidence", "blurry_scan"]))
    elif f == "cross_document_mismatch":
        q = q.filter(ReviewTask.review_category == "cross_document_mismatch")
    elif f == "incomplete":
        q = q.filter(ReviewTask.review_category == "incomplete")

    tasks = q.all()
    return {"items": [_serialize_review_task(t) for t in tasks], "total": len(tasks)}


@router.get("/{document_id}")
def get_review_detail(
    document_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    auth_hdr = request.headers.get("Authorization", "")
    token = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    detail = serialize_document_detail(doc, mask_sensitive=True, token=token)
    detail["review_task"] = _serialize_review_task(doc.review_task) if doc.review_task else None
    return detail


@router.post("/{document_id}/correct")
def correct_field(
    document_id: str,
    payload: CorrectionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    if (
        current_user.role == ROLE_KYC_EXECUTIVE
        and payload.field_name not in EXECUTIVE_PERMITTED_FIELDS
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"KYC Operations Executive cannot modify protected field '{payload.field_name}'. "
                "Senior KYC Checker authorization is required."
            ),
        )

    field_row = (
        db.query(ExtractedField)
        .filter(
            ExtractedField.document_id == doc.id,
            ExtractedField.field_name == payload.field_name,
        )
        .first()
    )
    if not field_row:
        raise HTTPException(
            status_code=404,
            detail=f"Field '{payload.field_name}' not found for document '{document_id}'.",
        )

    previous_val = field_row.current_value
    new_val = (
        previous_val
        if payload.action_type == "confirm"
        else (payload.updated_value.strip() if payload.updated_value is not None else "")
    )

    if payload.action_type == "edit" and not new_val:
        raise HTTPException(
            status_code=400,
            detail="Updated value cannot be empty when editing a field.",
        )

    field_row.current_value = new_val
    field_row.is_corrected = True
    field_row.corrected_by_id = current_user.id
    field_row.corrected_at = utcnow()
    field_row.is_flagged = False
    field_row.flag_reason = None
    field_row.validation_status = "valid"
    field_row.validation_message = (
        "Confirmed by reviewer." if payload.action_type == "confirm" else "Corrected by reviewer."
    )

    db.add(
        Correction(
            document_id=doc.id,
            field_name=payload.field_name,
            previous_value=previous_val,
            updated_value=new_val,
            correction_reason=payload.correction_reason.strip(),
            action_type=payload.action_type,
            reviewer_id=current_user.id,
        )
    )

    record_audit_event(
        db,
        document_db_id=doc.id,
        user=current_user,
        action_performed="FIELD_CONFIRMED" if payload.action_type == "confirm" else "FIELD_CORRECTED",
        field_name=payload.field_name,
        previous_value=previous_val,
        updated_value=new_val,
        correction_reason=payload.correction_reason.strip(),
    )

    # Re-run validation engine on current values to keep rule checks consistent,
    # while preserving human-verified status on any corrected fields.
    db.flush()
    conf_thresh = get_setting_float(db, "confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD)
    any_blurry = any(p.is_blurry for p in doc.pages)
    field_inputs = {
        f.field_name: (f.current_value, 100.0 if f.is_corrected else f.confidence)
        for f in doc.fields
    }
    report = run_validation_engine(
        db,
        doc,
        field_inputs,
        confidence_threshold=conf_thresh,
        any_blurry_page=any_blurry,
    )

    db.query(ValidationResult).filter(ValidationResult.document_id == doc.id).delete()
    for chk in report.rule_checks:
        db.add(
            ValidationResult(
                document_id=doc.id,
                rule_code=chk.rule_code,
                rule_category=chk.rule_category,
                field_name=chk.field_name,
                passed=chk.passed,
                severity=chk.severity,
                message=chk.message,
            )
        )

    for f in doc.fields:
        if f.is_corrected and f.field_name == payload.field_name:
            # Keep reviewer's explicit confirmation unless cross-doc mismatch still exists
            outcome = report.field_outcomes.get(f.field_name)
            if outcome and outcome.status in {"invalid", "missing"}:
                f.validation_status = outcome.status
                f.validation_message = outcome.message
                f.is_flagged = True
                f.flag_reason = outcome.flag_reason
            continue
        outcome = report.field_outcomes.get(f.field_name)
        if outcome and not f.is_corrected:
            f.validation_status = outcome.status
            f.validation_message = outcome.message
            f.is_flagged = outcome.is_flagged
            f.flag_reason = outcome.flag_reason

    doc.assigned_reviewer_id = current_user.id
    if doc.review_task:
        doc.review_task.status = "in_review"
        doc.review_task.assigned_reviewer_id = current_user.id
        remaining_flags = [f.field_name for f in doc.fields if f.is_flagged]
        doc.review_task.flagged_fields = ",".join(remaining_flags)
        if not remaining_flags:
            doc.review_task.review_reason = "All flagged fields addressed; ready for Senior Checker approval."
            doc.validation_status = "NEEDS REVIEW"
        else:
            doc.validation_status = report.overall_validation_status

    db.commit()
    db.refresh(doc)

    auth_hdr = request.headers.get("Authorization", "")
    token = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    detail = serialize_document_detail(doc, mask_sensitive=True, token=token)
    detail["review_task"] = _serialize_review_task(doc.review_task) if doc.review_task else None
    return detail


@router.post("/{document_id}/approve")
def approve_document(
    document_id: str,
    payload: Optional[DecisionRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles([ROLE_SENIOR_CHECKER])),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    # Do not approve documents with empty mandatory fields unless filled via correction first.
    missing_fields = [f.field_name for f in doc.fields if f.validation_status == "missing"]
    if missing_fields:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve incomplete document; missing fields must be filled first: {', '.join(missing_fields)}.",
        )

    prev_status = doc.validation_status
    doc.validation_status = "APPROVED"
    doc.processing_status = "completed"
    doc.assigned_reviewer_id = current_user.id

    if doc.review_task:
        doc.review_task.status = "approved"
        doc.review_task.assigned_reviewer_id = current_user.id
        doc.review_task.reviewed_at = utcnow()
    else:
        db.add(
            ReviewTask(
                document_id=doc.id,
                priority="Low",
                flagged_fields="",
                review_reason=payload.reason if payload and payload.reason else "Approved by Senior Checker.",
                review_category="low_confidence",
                status="approved",
                assigned_reviewer_id=current_user.id,
                reviewed_at=utcnow(),
            )
        )

    record_audit_event(
        db,
        document_db_id=doc.id,
        user=current_user,
        action_performed="DOCUMENT_APPROVED",
        field_name="validation_status",
        previous_value=prev_status,
        updated_value="APPROVED",
        correction_reason=(payload.reason if payload and payload.reason else "Verified and approved by Senior KYC Checker."),
    )
    db.commit()
    return {"status": "approved", "document_id": doc.document_id, "validation_status": doc.validation_status}


@router.post("/{document_id}/escalate")
def escalate_document(
    document_id: str,
    payload: Optional[DecisionRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles([ROLE_SENIOR_CHECKER])),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    reason = (payload.reason if payload and payload.reason else None) or "Escalated for senior compliance investigation."
    doc.validation_status = "NEEDS REVIEW"
    doc.processing_status = "pending_review"
    doc.assigned_reviewer_id = current_user.id

    if doc.review_task:
        doc.review_task.status = "escalated"
        doc.review_task.priority = "High"
        doc.review_task.review_reason = reason
        doc.review_task.assigned_reviewer_id = current_user.id
        doc.review_task.reviewed_at = utcnow()
    else:
        db.add(
            ReviewTask(
                document_id=doc.id,
                priority="High",
                flagged_fields="",
                review_reason=reason,
                review_category="escalated",
                status="escalated",
                assigned_reviewer_id=current_user.id,
                reviewed_at=utcnow(),
            )
        )

    record_audit_event(
        db,
        document_db_id=doc.id,
        user=current_user,
        action_performed="DOCUMENT_ESCALATED",
        field_name="review_status",
        previous_value="pending",
        updated_value="escalated",
        correction_reason=reason,
    )
    db.commit()
    return {"status": "escalated", "document_id": doc.document_id}


@router.post("/{document_id}/return")
def return_document(
    document_id: str,
    payload: Optional[DecisionRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles([ROLE_SENIOR_CHECKER])),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    reason = (payload.reason if payload and payload.reason else None) or "Returned to KYC Operations Executive for customer follow-up."
    doc.validation_status = "NEEDS REVIEW"
    doc.processing_status = "pending_review"

    if doc.review_task:
        doc.review_task.status = "returned"
        doc.review_task.review_reason = reason
        doc.review_task.reviewed_at = utcnow()

    record_audit_event(
        db,
        document_db_id=doc.id,
        user=current_user,
        action_performed="DOCUMENT_RETURNED",
        field_name="review_status",
        previous_value="in_review",
        updated_value="returned",
        correction_reason=reason,
    )
    db.commit()
    return {"status": "returned", "document_id": doc.document_id}
