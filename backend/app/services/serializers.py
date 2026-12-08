"""Shared serialization and structured JSON builders with privacy-first masking."""
from typing import Any, Dict, List

from ..models import Document, ExtractedField
from .masking import mask_field_value, redact_sensitive_text_for_log


def build_structured_json(doc: Document, *, mask_sensitive: bool = True) -> Dict[str, Any]:
    """Build the standardized VeriKYC structured JSON payload for a document."""
    fields_map: Dict[str, Any] = {}
    ordered_fields = ["full_name", "date_of_birth", "document_date", "id_number", "address"]
    by_name = {f.field_name: f for f in doc.fields}

    for fname in ordered_fields:
        f_obj: ExtractedField | None = by_name.get(fname)
        if not f_obj:
            continue
        # Omit optional document_date if not present and valid/unused
        if fname == "document_date" and not f_obj.current_value and f_obj.validation_status == "valid":
            continue

        val = mask_field_value(fname, f_obj.current_value, mask_sensitive=mask_sensitive)
        fields_map[fname] = {
            "value": val,
            "confidence": f_obj.confidence,
            "status": f_obj.validation_status,
            "is_corrected": f_obj.is_corrected,
        }

    return {
        "document_id": doc.document_id,
        "application_id": doc.application_id,
        "document_type": doc.document_type,
        "extraction_method": doc.extraction_method or "Tesseract OCR",
        "is_demo": bool(doc.is_demo),
        "sensitive_values_masked": mask_sensitive,
        "fields": fields_map,
        "validation_status": doc.validation_status,
        "processing_status": doc.processing_status,
    }


def serialize_document_summary(doc: Document) -> Dict[str, Any]:
    return {
        "id": doc.id,
        "document_id": doc.document_id,
        "application_id": doc.application_id,
        "original_filename": doc.original_filename,
        "file_type": doc.file_type,
        "file_size_bytes": doc.file_size_bytes,
        "document_type": doc.document_type,
        "predicted_document_type": doc.predicted_document_type,
        "classification_confidence": doc.classification_confidence,
        "requires_manual_classification": bool(doc.requires_manual_classification),
        "processing_status": doc.processing_status,
        "validation_status": doc.validation_status,
        "extraction_method": doc.extraction_method,
        "page_count": doc.page_count,
        "is_demo": bool(doc.is_demo),
        "demo_case_label": doc.demo_case_label,
        "uploaded_by_name": doc.uploaded_by.full_name if doc.uploaded_by else None,
        "assigned_reviewer_name": doc.assigned_reviewer.full_name if doc.assigned_reviewer else None,
        "upload_duration_ms": doc.upload_duration_ms,
        "ocr_duration_ms": doc.ocr_duration_ms,
        "validation_duration_ms": doc.validation_duration_ms,
        "total_duration_ms": doc.total_duration_ms,
        "error_message": doc.error_message,
        "uploaded_at": doc.uploaded_at,
        "processed_at": doc.processed_at,
    }


def serialize_document_detail(
    doc: Document,
    *,
    mask_sensitive: bool = True,
    token: str = "",
) -> Dict[str, Any]:
    summary = serialize_document_summary(doc)
    token_qs = f"?token={token}" if token else ""

    pages = [
        {
            "id": p.id,
            "page_number": p.page_number,
            "image_url": f"/api/documents/{doc.document_id}/pages/{p.page_number}/image{token_qs}",
            "preprocessed_image_url": f"/api/documents/{doc.document_id}/pages/{p.page_number}/image?variant=preprocessed"
            + (f"&token={token}" if token else ""),
            "width": p.width,
            "height": p.height,
            "blur_score": p.blur_score,
            "is_blurry": bool(p.is_blurry),
            "quality_status": p.quality_status,
            "skew_angle": p.skew_angle,
            "raw_ocr_text": redact_sensitive_text_for_log(p.raw_ocr_text or ""),
            "ocr_mean_confidence": p.ocr_mean_confidence,
        }
        for p in sorted(doc.pages, key=lambda x: x.page_number)
    ]

    fields_out: List[Dict[str, Any]] = []
    for f in doc.fields:
        is_sensitive_field = f.field_name == "id_number"
        display_val = mask_field_value(f.field_name, f.current_value, mask_sensitive=mask_sensitive)
        orig_display = mask_field_value(f.field_name, f.original_value, mask_sensitive=mask_sensitive)
        bbox = None
        if (
            f.bbox_x is not None
            and f.bbox_y is not None
            and f.bbox_w is not None
            and f.bbox_h is not None
        ):
            bbox = {"x": f.bbox_x, "y": f.bbox_y, "w": f.bbox_w, "h": f.bbox_h}

        fields_out.append(
            {
                "id": f.id,
                "field_name": f.field_name,
                "original_value": orig_display,
                "current_value": display_val,
                "display_value": display_val,
                "is_masked": bool(mask_sensitive and is_sensitive_field and f.current_value),
                "confidence": f.confidence,
                "validation_status": f.validation_status,
                "validation_message": f.validation_message,
                "is_flagged": bool(f.is_flagged),
                "flag_reason": f.flag_reason,
                "page_number": f.page_number,
                "bbox": bbox,
                "is_corrected": bool(f.is_corrected),
                "corrected_at": f.corrected_at,
            }
        )

    validations = [
        {
            "id": v.id,
            "rule_code": v.rule_code,
            "rule_category": v.rule_category,
            "field_name": v.field_name,
            "passed": bool(v.passed),
            "severity": v.severity,
            "message": v.message,
            "created_at": v.created_at,
        }
        for v in doc.validations
    ]

    corrections = [
        {
            "id": c.id,
            "field_name": c.field_name,
            "previous_value": mask_field_value(c.field_name, c.previous_value, mask_sensitive=mask_sensitive),
            "updated_value": mask_field_value(c.field_name, c.updated_value, mask_sensitive=mask_sensitive),
            "correction_reason": redact_sensitive_text_for_log(c.correction_reason or ""),
            "action_type": c.action_type,
            "reviewer_name": c.reviewer.full_name if c.reviewer else "Unknown",
            "created_at": c.created_at,
        }
        for c in sorted(doc.corrections, key=lambda x: x.created_at, reverse=True)
    ]

    return {
        **summary,
        "pages": pages,
        "fields": fields_out,
        "validations": validations,
        "corrections": corrections,
        "structured_json": build_structured_json(doc, mask_sensitive=mask_sensitive),
    }
