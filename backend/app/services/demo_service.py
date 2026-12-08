"""Synthetic demo data generator creating 5 realistic test cases (clearly labeled DEMO DATA)."""
from pathlib import Path
from typing import Dict, List, Tuple
import uuid

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sqlalchemy.orm import Session

from ..config import DEMO_DIR
from ..models import Correction, Document, ExtractedField, ReviewTask, User, utcnow
from .audit_service import record_audit_event
from .pipeline import process_document_pipeline


def _load_font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibrib.ttf" if bold else r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\courbd.ttf" if bold else r"C:\Windows\Fonts\cour.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_synthetic_doc(
    out_path: Path,
    *,
    header_title: str,
    subtitle: str,
    lines: List[Tuple[str, str]],
    card_style: bool = False,
    blur_radius: float = 0.0,
) -> Path:
    width, height = (1200, 760) if card_style else (1200, 1550)
    img = Image.new("RGB", (width, height), color=(252, 253, 255))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(34, bold=True)
    sub_font = _load_font(22, bold=False)
    label_font = _load_font(26, bold=True)
    val_font = _load_font(26, bold=False)
    badge_font = _load_font(18, bold=True)

    # Outer border & header band
    draw.rectangle([28, 28, width - 28, height - 28], outline=(20, 43, 74), width=4)
    draw.rectangle([28, 28, width - 28, 130], fill=(20, 43, 74))
    draw.text((56, 48), header_title, fill=(255, 255, 255), font=title_font)
    draw.text((56, 92), subtitle, fill=(180, 230, 225), font=sub_font)

    # Clear synthetic watermark badge
    draw.rectangle([width - 310, 48, width - 52, 92], fill=(13, 148, 136))
    draw.text((width - 290, 58), "SYNTHETIC DEMO DATA", fill=(255, 255, 255), font=badge_font)

    y = 180
    step = 95 if card_style else 120
    for label, value in lines:
        draw.text((64, y), f"{label}:", fill=(30, 41, 59), font=label_font)
        draw.text((380, y), value, fill=(15, 23, 42), font=val_font)
        draw.line([(64, y + 48), (width - 64, y + 48)], fill=(226, 232, 240), width=2)
        y += step

    draw.text(
        (64, height - 76),
        "DEMO RECORD ONLY - Fictional Name & Synthetic ID for VeriKYC Hackathon Prototype",
        fill=(100, 116, 139),
        font=badge_font,
    )

    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path), format="PNG")
    return out_path


def load_demo_dataset(db: Session, actor: User) -> Dict[str, object]:
    """Generate and process the 5 synthetic hackathon demo test cases."""
    existing_demo = db.query(Document).filter(Document.is_demo == True).count()  # noqa: E712
    if existing_demo > 0:
        return {
            "status": "already_loaded",
            "message": "Demo dataset is already present. Use Reset Demo Data to regenerate.",
            "count": existing_demo,
        }

    created_ids: List[str] = []

    def _create_and_process(
        doc_id: str,
        filename: str,
        img_path: Path,
        case_label: str,
        application_id: str | None = None,
        manual_type: str | None = None,
    ) -> Document:
        doc = Document(
            document_id=doc_id,
            application_id=application_id,
            original_filename=filename,
            stored_path=str(img_path),
            file_type="png",
            file_size_bytes=img_path.stat().st_size,
            document_type=manual_type or "Unclassified",
            processing_status="uploaded",
            validation_status="PENDING",
            is_demo=True,
            demo_case_label=case_label,
            uploaded_by_id=actor.id,
            upload_duration_ms=12.0,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        processed = process_document_pipeline(
            db,
            doc,
            actor,
            manual_document_type=manual_type,
            application_id=application_id,
        )
        created_ids.append(processed.document_id)
        return processed

    # CASE 1: Successful extraction -> APPROVED
    p1 = _render_synthetic_doc(
        DEMO_DIR / f"case1_{uuid.uuid4().hex[:6]}.png",
        header_title="NATIONAL SYNTHETIC IDENTITY CARD",
        subtitle="Identity Card | Government Demo Specimen",
        card_style=True,
        lines=[
            ("Full Name", "Aarav Kumar"),
            ("Date of Birth", "12-05-1999"),
            ("Gender", "Male"),
            ("ID Number", "4821-7390-1234"),
            ("Address", "14-22 Gandhi Nagar, Kurnool, Andhra Pradesh 518001"),
        ],
    )
    _create_and_process(
        "DEMO-1001",
        "demo_case1_clear_id_card.png",
        p1,
        "CASE 1 - Successful Extraction",
        application_id="APP-DEMO-01",
    )

    # CASE 2: Blurred document -> NEEDS REVIEW
    p2 = _render_synthetic_doc(
        DEMO_DIR / f"case2_{uuid.uuid4().hex[:6]}.png",
        header_title="NATIONAL SYNTHETIC IDENTITY CARD",
        subtitle="Identity Card | Blurred Scan Test",
        card_style=True,
        blur_radius=3.4,
        lines=[
            ("Full Name", "Meera Nair"),
            ("Date of Birth", "24-08-1995"),
            ("Gender", "Female"),
            ("ID Number", "7391-5520-8841"),
            ("Address", "22 MG Road, Vijayawada, Andhra Pradesh 520001"),
        ],
    )
    _create_and_process(
        "DEMO-1002",
        "demo_case2_blurred_id_card.png",
        p2,
        "CASE 2 - Blurred Document",
        application_id="APP-DEMO-02",
    )

    # CASE 3: Incomplete application (missing address) -> INCOMPLETE
    p3 = _render_synthetic_doc(
        DEMO_DIR / f"case3_{uuid.uuid4().hex[:6]}.png",
        header_title="CUSTOMER KYC APPLICATION FORM",
        subtitle="Know Your Customer (KYC) Account Opening Form",
        card_style=False,
        lines=[
            ("Full Name", "Vikram Reddy"),
            ("Date of Birth", "03-11-1992"),
            ("Application Date", "01-12-2026"),
            ("ID Number", "KYC-904218"),
            ("Permanent Address", ""),
            ("Declaration", "I hereby declare the above particulars are true."),
        ],
    )
    _create_and_process(
        "DEMO-1003",
        "demo_case3_incomplete_kyc_form.png",
        p3,
        "CASE 3 - Incomplete Application",
        application_id="APP-DEMO-03",
    )

    # CASE 4: Cross-document mismatch -> NEEDS REVIEW
    p4a = _render_synthetic_doc(
        DEMO_DIR / f"case4a_{uuid.uuid4().hex[:6]}.png",
        header_title="CUSTOMER KYC APPLICATION FORM",
        subtitle="Know Your Customer (KYC) Account Opening Form",
        card_style=False,
        lines=[
            ("Full Name", "Ananya Deshmukh"),
            ("Date of Birth", "19-07-1997"),
            ("Application Date", "02-12-2026"),
            ("ID Number", "5540-2219-4402"),
            ("Permanent Address", "88 Jubilee Hills Road, Hyderabad, Telangana 500033"),
        ],
    )
    _create_and_process(
        "DEMO-1004A",
        "demo_case4_kyc_form.png",
        p4a,
        "CASE 4 - Cross-Document Mismatch (Form)",
        application_id="APP-DEMO-04",
    )

    p4b = _render_synthetic_doc(
        DEMO_DIR / f"case4b_{uuid.uuid4().hex[:6]}.png",
        header_title="NATIONAL SYNTHETIC IDENTITY CARD",
        subtitle="Identity Card | Cross-Document Verification",
        card_style=True,
        lines=[
            ("Full Name", "Ananya D Verma"),
            ("Date of Birth", "19-07-1998"),
            ("ID Number", "5540-2219-4402"),
            ("Address", "88 Jubilee Hills Road, Hyderabad, Telangana 500033"),
        ],
    )
    _create_and_process(
        "DEMO-1004B",
        "demo_case4_id_card_mismatch.png",
        p4b,
        "CASE 4 - Cross-Document Mismatch (ID Card)",
        application_id="APP-DEMO-04",
    )

    # CASE 5: Correction and Audit (incorrect extracted field corrected by reviewer, ready for approval)
    p5 = _render_synthetic_doc(
        DEMO_DIR / f"case5_{uuid.uuid4().hex[:6]}.png",
        header_title="OFFICIAL LETTER - ADDRESS CONFIRMATION",
        subtitle="Official Letter | Branch Verification Specimen",
        card_style=False,
        lines=[
            ("Reference No", "LTR-2026-4410"),
            ("Letter Date", "05-11-2026"),
            ("Applicant Name", "Karth1k Subramanian"),
            ("ID Number", "LTR-2026-4410"),
            ("Confirmed Address", "45 Anna Salai, Teynampet, Chennai, Tamil Nadu 600002"),
            ("Authorized Signatory", "Branch Manager, Demo Banking Corp"),
        ],
    )
    doc5 = _create_and_process(
        "DEMO-1005",
        "demo_case5_correction_audit_letter.png",
        p5,
        "CASE 5 - Correction & Audit Trail",
        application_id="APP-DEMO-05",
    )

    # Apply a documented human correction on Case 5 retaining original_value and logging AuditLog
    name_field = (
        db.query(ExtractedField)
        .filter(ExtractedField.document_id == doc5.id, ExtractedField.field_name == "full_name")
        .first()
    )
    if name_field:
        prev_val = name_field.current_value or "Karth1k Subramanian"
        name_field.current_value = "Karthik Subramanian"
        name_field.validation_status = "valid"
        name_field.validation_message = "Corrected by reviewer against original letter."
        name_field.is_flagged = False
        name_field.flag_reason = None
        name_field.is_corrected = True
        name_field.corrected_by_id = actor.id
        name_field.corrected_at = utcnow()

        db.add(
            Correction(
                document_id=doc5.id,
                field_name="full_name",
                previous_value=prev_val,
                updated_value="Karthik Subramanian",
                correction_reason="Fixed OCR digit substitution ('1' -> 'i') verified against original official letter.",
                action_type="edit",
                reviewer_id=actor.id,
            )
        )
        record_audit_event(
            db,
            document_db_id=doc5.id,
            user=actor,
            action_performed="FIELD_CORRECTED",
            field_name="full_name",
            previous_value=prev_val,
            updated_value="Karthik Subramanian",
            correction_reason="Fixed OCR digit substitution ('1' -> 'i') verified against original official letter.",
        )

        # Ensure Case 5 is visible in Review Queue as ready for final Senior Checker approval
        rt5 = db.query(ReviewTask).filter(ReviewTask.document_id == doc5.id).first()
        if not rt5:
            rt5 = ReviewTask(
                document_id=doc5.id,
                priority="Medium",
                flagged_fields="full_name",
                review_reason="Corrected OCR typo in Full Name; awaiting Senior Checker approval.",
                review_category="low_confidence",
                status="in_review",
                assigned_reviewer_id=actor.id,
            )
            db.add(rt5)
        else:
            rt5.status = "in_review"
            rt5.review_reason = "Corrected OCR typo in Full Name; awaiting Senior Checker approval."
            rt5.assigned_reviewer_id = actor.id
        doc5.validation_status = "NEEDS REVIEW"
        doc5.processing_status = "pending_review"
        db.commit()

    return {
        "status": "loaded",
        "message": "Loaded 5 synthetic demo KYC cases (6 documents including cross-document pair).",
        "document_ids": created_ids,
    }


def reset_demo_dataset(db: Session) -> Dict[str, object]:
    """Delete only demo records (preserving real uploaded documents)."""
    demo_docs = db.query(Document).filter(Document.is_demo == True).all()  # noqa: E712
    count = len(demo_docs)
    for d in demo_docs:
        db.delete(d)
    db.commit()
    return {
        "status": "reset",
        "removed_count": count,
        "message": f"Removed {count} synthetic demo documents. Real uploaded documents were preserved.",
    }
