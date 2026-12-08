"""Database-driven metrics and analytics service for Dashboard and Reports."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from ..models import Document, DocumentPage, ExtractedField, ReviewTask


def _apply_date_filter(query, start_date: Optional[str], end_date: Optional[str]):
    if start_date:
        try:
            dt = datetime.fromisoformat(start_date)
            query = query.filter(Document.uploaded_at >= dt)
        except ValueError:
            pass
    if end_date:
        try:
            dt = datetime.fromisoformat(end_date) + timedelta(days=1)
            query = query.filter(Document.uploaded_at < dt)
        except ValueError:
            pass
    return query


def get_summary_metrics(
    db: Session,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_demo: bool = True,
) -> Dict[str, Any]:
    q = db.query(Document)
    if not include_demo:
        q = q.filter(Document.is_demo == False)  # noqa: E712
    q = _apply_date_filter(q, start_date, end_date)
    docs = q.all()

    total = len(docs)
    approved = sum(1 for d in docs if d.validation_status == "APPROVED")
    needs_review = sum(1 for d in docs if d.validation_status == "NEEDS REVIEW")
    incomplete = sum(1 for d in docs if d.validation_status == "INCOMPLETE")
    failed = sum(1 for d in docs if d.validation_status == "PROCESSING FAILED")

    durations = [d.total_duration_ms for d in docs if d.total_duration_ms is not None]
    avg_processing_ms = round(sum(durations) / len(durations), 1) if durations else 0.0
    total_pages = sum(d.page_count or 1 for d in docs)
    total_minutes = (sum(durations) / 60000.0) if durations else 0.0
    pages_per_minute = round(total_pages / total_minutes, 1) if total_minutes > 0 else 0.0

    stp_approved = sum(
        1
        for d in docs
        if d.validation_status == "APPROVED" and not d.review_task and not d.corrections
    )
    stp_rate = round((stp_approved / total) * 100.0, 1) if total > 0 else 0.0

    # Review queue analytics
    doc_ids = [d.id for d in docs]
    reviews = db.query(ReviewTask).filter(ReviewTask.document_id.in_(doc_ids)).all() if doc_ids else []
    review_pending = sum(1 for r in reviews if r.status in {"pending", "in_review", "returned"})
    review_approved = sum(1 for r in reviews if r.status == "approved")
    review_escalated = sum(1 for r in reviews if r.status == "escalated")

    review_durations_min = []
    for r in reviews:
        if r.reviewed_at and r.created_at:
            diff_min = (r.reviewed_at - r.created_at).total_seconds() / 60.0
            if diff_min >= 0:
                review_durations_min.append(diff_min)
    avg_review_time_min = round(sum(review_durations_min) / len(review_durations_min), 2) if review_durations_min else 0.0

    # OCR performance
    pages = db.query(DocumentPage).filter(DocumentPage.document_id.in_(doc_ids)).all() if doc_ids else []
    ocr_confs = [p.ocr_mean_confidence for p in pages if p.ocr_mean_confidence is not None]
    avg_ocr_conf = round(sum(ocr_confs) / len(ocr_confs), 1) if ocr_confs else None
    ocr_durations = [d.ocr_duration_ms for d in docs if d.ocr_duration_ms is not None]
    avg_ocr_ms = round(sum(ocr_durations) / len(ocr_durations), 1) if ocr_durations else 0.0
    blurry_pages = sum(1 for p in pages if p.is_blurry)

    return {
        "total_documents": total,
        "approved_count": approved,
        "pending_review_count": needs_review,
        "incomplete_count": incomplete,
        "failed_count": failed,
        "avg_processing_time_ms": avg_processing_ms,
        "stp_rate_percent": stp_rate,
        "pages_per_minute": pages_per_minute,
        "avg_review_time_minutes": avg_review_time_min,
        "review_queue": {
            "pending": review_pending,
            "reviewed": review_approved,
            "escalated": review_escalated,
        },
        "ocr_performance": {
            "avg_ocr_confidence": avg_ocr_conf,
            "avg_ocr_duration_ms": avg_ocr_ms,
            "total_pages_processed": len(pages),
            "blurry_pages_detected": blurry_pages,
        },
        "status_distribution": [
            {"name": "Approved", "value": approved, "color": "#16A34A"},
            {"name": "Needs Review", "value": needs_review, "color": "#D97706"},
            {"name": "Incomplete", "value": incomplete, "color": "#0284C7"},
            {"name": "Processing Failed", "value": failed, "color": "#DC2626"},
        ],
    }


def get_activity_series(
    db: Session,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    q = _apply_date_filter(db.query(Document), start_date, end_date)
    docs = q.order_by(Document.uploaded_at.asc()).all()

    by_day: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "approved": 0, "needs_review": 0, "incomplete": 0, "failed": 0}
    )
    by_category = Counter()

    for d in docs:
        day_key = d.uploaded_at.strftime("%Y-%m-%d") if d.uploaded_at else "Unknown"
        by_day[day_key]["total"] += 1
        if d.validation_status == "APPROVED":
            by_day[day_key]["approved"] += 1
        elif d.validation_status == "NEEDS REVIEW":
            by_day[day_key]["needs_review"] += 1
        elif d.validation_status == "INCOMPLETE":
            by_day[day_key]["incomplete"] += 1
        elif d.validation_status == "PROCESSING FAILED":
            by_day[day_key]["failed"] += 1

        by_category[d.document_type or "Unclassified"] += 1

    daily_volume = [{"date": k, **v} for k, v in sorted(by_day.items())]
    classification_distribution = [
        {"category": k, "count": v} for k, v in by_category.most_common()
    ]
    return {
        "daily_volume": daily_volume,
        "classification_distribution": classification_distribution,
    }


def get_validation_analytics(
    db: Session,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    q = _apply_date_filter(db.query(Document), start_date, end_date)
    doc_ids = [d.id for d in q.all()]
    if not doc_ids:
        return {"flagged_fields": [], "total_flagged_occurrences": 0}

    flagged = (
        db.query(ExtractedField)
        .filter(ExtractedField.document_id.in_(doc_ids), ExtractedField.is_flagged == True)  # noqa: E712
        .all()
    )
    counts = Counter(f.field_name for f in flagged)
    return {
        "flagged_fields": [
            {"field": k.replace("_", " ").title(), "field_key": k, "count": v}
            for k, v in counts.most_common()
        ],
        "total_flagged_occurrences": len(flagged),
    }
