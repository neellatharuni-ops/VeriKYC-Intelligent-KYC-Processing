"""End-to-end document processing pipeline: Preprocess -> Classify -> OCR -> Extract -> Validate."""
from pathlib import Path
from typing import Optional
import time

from sqlalchemy.orm import Session

from .audit_service import record_audit_event
from .classifier import classify_document
from .extractor import extract_fields_from_pages
from .ocr_service import PageOCRResult, run_ocr_on_image
from .preprocessing import preprocess_document
from .validation import run_validation_engine
from .masking import redact_sensitive_text_for_log
from ..config import DEFAULT_BLUR_THRESHOLD, DEFAULT_CONFIDENCE_THRESHOLD, OCR_LANG, UPLOAD_DIR
from ..models import (
    AppSetting,
    Document,
    DocumentPage,
    ExtractedField,
    ReviewTask,
    User,
    ValidationResult,
    utcnow,
)


def get_setting_float(db: Session, key: str, default: float) -> float:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if not row:
        return default
    try:
        return float(row.value)
    except ValueError:
        return default


def get_setting_str(db: Session, key: str, default: str) -> str:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    return row.value if row and row.value else default


def process_document_pipeline(
    db: Session,
    document: Document,
    actor: User,
    *,
    manual_document_type: Optional[str] = None,
    application_id: Optional[str] = None,
) -> Document:
    """Run full CPU-friendly KYC processing on a Document record and persist all outputs."""
    t_start = time.perf_counter()

    if application_id is not None:
        document.application_id = application_id.strip() or None

    confidence_threshold = get_setting_float(db, "confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD)
    blur_threshold = get_setting_float(db, "blur_threshold", DEFAULT_BLUR_THRESHOLD)
    ocr_lang = get_setting_str(db, "ocr_lang", OCR_LANG)

    # Clear prior processing artifacts if re-processing
    db.query(DocumentPage).filter(DocumentPage.document_id == document.id).delete()
    db.query(ExtractedField).filter(ExtractedField.document_id == document.id).delete()
    db.query(ValidationResult).filter(ValidationResult.document_id == document.id).delete()
    db.query(ReviewTask).filter(ReviewTask.document_id == document.id).delete()
    db.flush()

    document.processing_status = "processing"
    document.error_message = None
    db.flush()

    pages_dir = UPLOAD_DIR / f"pages_{document.document_id}"

    try:
        # STEP 2: Preprocess image / PDF pages
        preprocessed_pages = preprocess_document(
            Path(document.stored_path),
            document.file_type,
            pages_dir,
            blur_threshold=blur_threshold,
        )
        document.page_count = len(preprocessed_pages)

        # STEP 3 & 4: OCR extraction on each page
        t_ocr_start = time.perf_counter()
        ocr_results: list[PageOCRResult] = []
        fallback_texts: list[str] = []
        used_pdf_text = False

        for p_res in preprocessed_pages:
            # Always run Tesseract OCR on the page image for real OCR coordinates & confidences
            ocr_page = run_ocr_on_image(
                Path(p_res.preprocessed_image_path),
                page_number=p_res.page_number,
                lang=ocr_lang,
            )
            # If Tesseract on thresholded image yielded very little text, try original rendered PNG
            if len((ocr_page.text or "").strip()) < 15:
                orig_ocr = run_ocr_on_image(
                    Path(p_res.original_image_path),
                    page_number=p_res.page_number,
                    lang=ocr_lang,
                )
                if len((orig_ocr.text or "").strip()) > len((ocr_page.text or "").strip()):
                    ocr_page = orig_ocr

            if not ocr_page.text.strip() and p_res.embedded_pdf_text:
                used_pdf_text = True
            fallback_texts.append(p_res.embedded_pdf_text)
            ocr_results.append(ocr_page)

            db.add(
                DocumentPage(
                    document_id=document.id,
                    page_number=p_res.page_number,
                    original_image_path=p_res.original_image_path,
                    preprocessed_image_path=p_res.preprocessed_image_path,
                    width=p_res.width,
                    height=p_res.height,
                    blur_score=p_res.blur_score,
                    is_blurry=p_res.is_blurry,
                    quality_status=p_res.quality_status,
                    skew_angle=p_res.skew_angle,
                    raw_ocr_text=ocr_page.text or p_res.embedded_pdf_text,
                    ocr_mean_confidence=ocr_page.mean_confidence,
                )
            )

        ocr_duration_ms = round((time.perf_counter() - t_ocr_start) * 1000.0, 2)
        document.ocr_duration_ms = ocr_duration_ms
        document.extraction_method = (
            "PyMuPDF Embedded Text + Tesseract OCR" if used_pdf_text else ocr_results[0].engine
        )

        combined_text = "\n\n".join(
            (r.text or fb or "") for r, fb in zip(ocr_results, fallback_texts)
        ).strip()

        # STEP 3: Classification
        clf = classify_document(combined_text, preprocessed_pages, document.original_filename)
        document.predicted_document_type = clf.predicted_type
        document.classification_confidence = clf.confidence

        if manual_document_type and manual_document_type.strip():
            document.document_type = manual_document_type.strip()
            document.classification_manual_override = True
            document.requires_manual_classification = False
        else:
            document.document_type = clf.predicted_type
            document.classification_manual_override = False
            document.requires_manual_classification = clf.requires_manual_confirmation

        # STEP 5: Structured field extraction
        candidates = extract_fields_from_pages(
            document.document_type,
            ocr_results,
            fallback_texts=fallback_texts,
        )

        # STEP 6 & 7: Validation + Confidence evaluation
        t_val_start = time.perf_counter()
        field_inputs = {
            fname: (cand.value, cand.confidence)
            for fname, cand in candidates.items()
        }
        any_blurry = any(p.is_blurry for p in preprocessed_pages)

        val_report = run_validation_engine(
            db,
            document,
            field_inputs,
            confidence_threshold=confidence_threshold,
            any_blurry_page=any_blurry,
        )
        document.validation_duration_ms = round((time.perf_counter() - t_val_start) * 1000.0, 2)

        for fname, cand in candidates.items():
            outcome = val_report.field_outcomes.get(fname)
            db.add(
                ExtractedField(
                    document_id=document.id,
                    field_name=fname,
                    original_value=cand.value,
                    current_value=cand.value,
                    confidence=cand.confidence,
                    validation_status=outcome.status if outcome else "missing",
                    validation_message=outcome.message if outcome else None,
                    is_flagged=outcome.is_flagged if outcome else False,
                    flag_reason=outcome.flag_reason if outcome else None,
                    page_number=cand.page_number,
                    bbox_x=cand.bbox_x,
                    bbox_y=cand.bbox_y,
                    bbox_w=cand.bbox_w,
                    bbox_h=cand.bbox_h,
                    is_corrected=False,
                )
            )

        for chk in val_report.rule_checks:
            db.add(
                ValidationResult(
                    document_id=document.id,
                    rule_code=chk.rule_code,
                    rule_category=chk.rule_category,
                    field_name=chk.field_name,
                    passed=chk.passed,
                    severity=chk.severity,
                    message=chk.message,
                )
            )

        document.validation_status = val_report.overall_validation_status
        document.processing_status = val_report.processing_status
        document.processed_at = utcnow()
        document.total_duration_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

        if val_report.review_needed:
            reason_summary = "; ".join(val_report.review_reasons[:3]) or "Manual review required."
            db.add(
                ReviewTask(
                    document_id=document.id,
                    priority=val_report.review_priority,
                    flagged_fields=",".join(val_report.flagged_fields),
                    review_reason=reason_summary,
                    review_category=val_report.review_category,
                    status="pending",
                    assigned_reviewer_id=None,
                )
            )

        record_audit_event(
            db,
            document_db_id=document.id,
            user=actor,
            action_performed="DOCUMENT_PROCESSED",
            field_name=None,
            previous_value=None,
            updated_value=document.validation_status,
            correction_reason=f"Classified as {document.document_type}; status {document.validation_status}.",
        )
        db.commit()
        db.refresh(document)
        return document

    except Exception as exc:
        db.rollback()
        document.processing_status = "failed"
        document.validation_status = "PROCESSING FAILED"
        document.error_message = redact_sensitive_text_for_log(str(exc))
        document.processed_at = utcnow()
        document.total_duration_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        db.add(
            ValidationResult(
                document_id=document.id,
                rule_code="PROCESSING_ERROR",
                rule_category="system",
                field_name=None,
                passed=False,
                severity="error",
                message=f"Document processing failed: {redact_sensitive_text_for_log(str(exc))}",
            )
        )
        record_audit_event(
            db,
            document_db_id=document.id,
            user=actor,
            action_performed="PROCESSING_FAILED",
            correction_reason=redact_sensitive_text_for_log(str(exc))[:300],
        )
        db.commit()
        db.refresh(document)
        return document
