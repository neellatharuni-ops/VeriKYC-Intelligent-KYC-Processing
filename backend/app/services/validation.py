"""Independent KYC Validation Engine (mandatory, date, ID format, address, cross-doc, confidence)."""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
import re

from sqlalchemy.orm import Session

from ..models import Document, ExtractedField


@dataclass
class FieldValidationOutcome:
    field_name: str
    status: str  # valid | needs_review | invalid | missing
    message: str
    is_flagged: bool
    flag_reason: Optional[str] = None


@dataclass
class RuleCheckOutcome:
    rule_code: str
    rule_category: str
    field_name: Optional[str]
    passed: bool
    severity: str  # info | warning | error
    message: str


@dataclass
class DocumentValidationReport:
    overall_validation_status: str  # APPROVED | NEEDS REVIEW | INCOMPLETE | PROCESSING FAILED
    processing_status: str  # completed | pending_review | failed
    field_outcomes: Dict[str, FieldValidationOutcome] = field(default_factory=dict)
    rule_checks: List[RuleCheckOutcome] = field(default_factory=list)
    review_needed: bool = False
    review_priority: str = "Medium"
    review_category: str = "low_confidence"
    review_reasons: List[str] = field(default_factory=list)
    flagged_fields: List[str] = field(default_factory=list)


MANDATORY_FIELDS_BY_TYPE: Dict[str, List[str]] = {
    "KYC Application Form": ["full_name", "date_of_birth", "id_number", "address"],
    "Identity Card": ["full_name", "date_of_birth", "id_number", "address"],
    "Receipt": ["full_name", "document_date", "id_number"],
    "Official Letter": ["full_name", "document_date", "id_number", "address"],
    "Unclassified": ["full_name", "id_number", "address"],
}

ID_PATTERNS_BY_TYPE: Dict[str, List[Tuple[str, str]]] = {
    "Identity Card": [
        ("12-digit synthetic ID", r"^\d{4}[\s\-]?\d{4}[\s\-]?\d{4}$"),
        ("10-char alphanumeric tax ID", r"^[A-Z]{5}\d{4}[A-Z]$"),
        ("Standard card ID", r"^(?:ID|VID|KYC|DEMO)[A-Z0-9\-]{3,18}$"),
    ],
    "KYC Application Form": [
        ("12-digit synthetic ID", r"^\d{4}[\s\-]?\d{4}[\s\-]?\d{4}$"),
        ("10-char alphanumeric tax ID", r"^[A-Z]{5}\d{4}[A-Z]$"),
        ("KYC reference ID", r"^(?:KYC|ID|APP|DEMO)[A-Z0-9\-]{3,18}$"),
    ],
    "Receipt": [
        ("Receipt / reference ID", r"^(?:REC|TXN|INV|KYC|DEMO)[A-Z0-9\-]{3,20}$"),
        ("Alphanumeric ID", r"^[A-Z0-9\-]{6,20}$"),
    ],
    "Official Letter": [
        ("Letter / reference ID", r"^(?:LTR|REF|KYC|ID|DEMO)[A-Z0-9\-]{3,20}$"),
        ("12-digit synthetic ID", r"^\d{4}[\s\-]?\d{4}[\s\-]?\d{4}$"),
    ],
}

DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %b %Y", "%d %B %Y"]


def parse_supported_date(raw_date: Optional[str]) -> Optional[date]:
    if not raw_date:
        return None
    cleaned = re.sub(r"\s+", " ", raw_date.strip())
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def validate_date_value(field_name: str, raw_date: Optional[str]) -> Tuple[str, str]:
    if not raw_date or not raw_date.strip():
        return "missing", f"{field_name.replace('_', ' ').title()} is missing."

    parsed = parse_supported_date(raw_date)
    if not parsed:
        return "invalid", f"Invalid or impossible calendar date '{raw_date}'. Supported: DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD."

    today = date.today()
    if parsed > today:
        return "invalid", f"Date '{raw_date}' is in the future."
    if field_name == "date_of_birth":
        age = (today - parsed).days / 365.25
        if age < 18:
            return "needs_review", f"Applicant age ({int(age)}) is below 18; manual compliance review required."
        if age > 115:
            return "invalid", f"Date of birth '{raw_date}' yields implausible age ({int(age)})."
    return "valid", f"Valid date format ({parsed.isoformat()})."


def validate_id_number(doc_type: str, raw_id: Optional[str]) -> Tuple[str, str]:
    if not raw_id or not raw_id.strip():
        return "missing", "ID Number is missing."

    cleaned = raw_id.strip().upper()
    patterns = ID_PATTERNS_BY_TYPE.get(doc_type, ID_PATTERNS_BY_TYPE["KYC Application Form"])
    for label, pat in patterns:
        if re.match(pat, cleaned):
            return "valid", f"Matches {label} format (format check only; does not verify government authenticity)."

    return "invalid", "Malformed ID Number format against document-specific rules."


def validate_address(raw_addr: Optional[str], is_mandatory: bool) -> Tuple[str, str]:
    if not raw_addr or not raw_addr.strip():
        if is_mandatory:
            return "missing", "Mandatory address is missing."
        return "valid", "Address optional for this category."

    text = raw_addr.strip()
    tokens = [t for t in re.split(r"[\s,]+", text) if t]
    alnum_ratio = sum(1 for c in text if c.isalnum() or c.isspace() or c in ",-./#") / max(1, len(text))

    if len(text) < 12 or len(tokens) < 3:
        return "needs_review", "Address appears incomplete or suspiciously short; verify against original scan."
    if alnum_ratio < 0.8:
        return "needs_review", "Address contains noisy or unreadable OCR characters; manual verification needed."
    return "valid", "Address structure passes completeness check."


def _normalize_name(val: Optional[str]) -> str:
    return "".join(ch.lower() for ch in (val or "") if ch.isalpha())


def _normalize_id(val: Optional[str]) -> str:
    return "".join(ch.lower() for ch in (val or "") if ch.isalnum())


def run_validation_engine(
    db: Session,
    document: Document,
    field_values: Dict[str, Tuple[Optional[str], Optional[float]]],
    *,
    confidence_threshold: float = 75.0,
    any_blurry_page: bool = False,
) -> DocumentValidationReport:
    """Validate mandatory fields, dates, ID format, address, OCR confidence, and cross-document consistency."""
    doc_type = document.document_type or "Unclassified"
    mandatory = set(MANDATORY_FIELDS_BY_TYPE.get(doc_type, MANDATORY_FIELDS_BY_TYPE["Unclassified"]))

    report = DocumentValidationReport(
        overall_validation_status="APPROVED",
        processing_status="completed",
    )

    if any_blurry_page:
        report.rule_checks.append(
            RuleCheckOutcome(
                rule_code="IMG_QUALITY_BLUR",
                rule_category="image_quality",
                field_name=None,
                passed=False,
                severity="warning",
                message="Document scan has low sharpness (blur detected); human verification recommended.",
            )
        )
        report.review_needed = True
        report.review_category = "blurry_scan"
        report.review_reasons.append("Blurred or low-quality document scan detected")
    else:
        report.rule_checks.append(
            RuleCheckOutcome(
                rule_code="IMG_QUALITY_OK",
                rule_category="image_quality",
                field_name=None,
                passed=True,
                severity="info",
                message="Document image sharpness passes quality threshold.",
            )
        )

    missing_mandatory: List[str] = []

    # 1. Full Name
    name_val, name_conf = field_values.get("full_name", (None, None))
    if not name_val or not name_val.strip():
        status, msg = "missing", "Mandatory Full Name is missing."
        if "full_name" in mandatory:
            missing_mandatory.append("full_name")
    elif len(name_val.strip()) < 3 or sum(1 for ch in name_val if ch.isalpha()) < 2:
        status, msg = "needs_review", "Extracted name is unusually short or contains non-alphabetic noise."
    else:
        status, msg = "valid", "Full Name present and formatted cleanly."
    report.field_outcomes["full_name"] = FieldValidationOutcome(
        field_name="full_name",
        status=status,
        message=msg,
        is_flagged=(status != "valid"),
        flag_reason=msg if status != "valid" else None,
    )
    report.rule_checks.append(
        RuleCheckOutcome(
            rule_code="MANDATORY_NAME",
            rule_category="mandatory",
            field_name="full_name",
            passed=(status == "valid"),
            severity="error" if status == "missing" else ("warning" if status != "valid" else "info"),
            message=msg,
        )
    )

    # 2. Date of Birth
    dob_val, dob_conf = field_values.get("date_of_birth", (None, None))
    if "date_of_birth" in mandatory or (dob_val and dob_val.strip()):
        dob_status, dob_msg = validate_date_value("date_of_birth", dob_val)
        if dob_status == "missing" and "date_of_birth" in mandatory:
            missing_mandatory.append("date_of_birth")
        report.field_outcomes["date_of_birth"] = FieldValidationOutcome(
            field_name="date_of_birth",
            status=dob_status,
            message=dob_msg,
            is_flagged=(dob_status != "valid"),
            flag_reason=dob_msg if dob_status != "valid" else None,
        )
        report.rule_checks.append(
            RuleCheckOutcome(
                rule_code="DATE_VALIDATION_DOB",
                rule_category="date",
                field_name="date_of_birth",
                passed=(dob_status == "valid"),
                severity="error" if dob_status in {"missing", "invalid"} else ("warning" if dob_status != "valid" else "info"),
                message=dob_msg,
            )
        )
    else:
        report.field_outcomes["date_of_birth"] = FieldValidationOutcome(
            field_name="date_of_birth",
            status="valid",
            message="Date of Birth not required for this document category.",
            is_flagged=False,
        )

    # 3. Document Date (when applicable)
    doc_date_val, doc_date_conf = field_values.get("document_date", (None, None))
    if "document_date" in mandatory or (doc_date_val and doc_date_val.strip()):
        dd_status, dd_msg = validate_date_value("document_date", doc_date_val)
        if dd_status == "missing" and "document_date" in mandatory:
            missing_mandatory.append("document_date")
        report.field_outcomes["document_date"] = FieldValidationOutcome(
            field_name="document_date",
            status=dd_status,
            message=dd_msg,
            is_flagged=(dd_status != "valid"),
            flag_reason=dd_msg if dd_status != "valid" else None,
        )
        report.rule_checks.append(
            RuleCheckOutcome(
                rule_code="DATE_VALIDATION_DOC",
                rule_category="date",
                field_name="document_date",
                passed=(dd_status == "valid"),
                severity="error" if dd_status in {"missing", "invalid"} else ("warning" if dd_status != "valid" else "info"),
                message=dd_msg,
            )
        )
    else:
        report.field_outcomes["document_date"] = FieldValidationOutcome(
            field_name="document_date",
            status="valid",
            message="Document date optional for this category.",
            is_flagged=False,
        )

    # Cross-field date consistency: a document cannot be dated before the applicant's DOB.
    parsed_dob = parse_supported_date(dob_val)
    parsed_doc_date = parse_supported_date(doc_date_val)
    if parsed_dob and parsed_doc_date and parsed_doc_date < parsed_dob:
        msg = "Document date is earlier than the applicant's date of birth; verify both dates against the source image."
        dob_outcome = report.field_outcomes.get("date_of_birth")
        if dob_outcome:
            dob_outcome.status = "invalid"
            dob_outcome.message = msg
            dob_outcome.is_flagged = True
            dob_outcome.flag_reason = msg
        report.rule_checks.append(
            RuleCheckOutcome(
                rule_code="CROSS_DATE_DOB_AFTER_DOCUMENT",
                rule_category="cross_field",
                field_name="date_of_birth",
                passed=False,
                severity="error",
                message=msg,
            )
        )
        report.review_needed = True
        report.review_category = "cross_field_mismatch"
        report.review_reasons.append("Date of birth is later than the document date")

    # 4. ID Number
    id_val, id_conf = field_values.get("id_number", (None, None))
    id_status, id_msg = validate_id_number(doc_type, id_val)
    if id_status == "missing" and "id_number" in mandatory:
        missing_mandatory.append("id_number")
    report.field_outcomes["id_number"] = FieldValidationOutcome(
        field_name="id_number",
        status=id_status,
        message=id_msg,
        is_flagged=(id_status != "valid"),
        flag_reason=id_msg if id_status != "valid" else None,
    )
    report.rule_checks.append(
        RuleCheckOutcome(
            rule_code="ID_FORMAT_CHECK",
            rule_category="id_format",
            field_name="id_number",
            passed=(id_status == "valid"),
            severity="error" if id_status in {"missing", "invalid"} else "info",
            message=id_msg,
        )
    )

    # 5. Address
    addr_val, addr_conf = field_values.get("address", (None, None))
    addr_mandatory = "address" in mandatory
    addr_status, addr_msg = validate_address(addr_val, addr_mandatory)
    if addr_status == "missing" and addr_mandatory:
        missing_mandatory.append("address")
    report.field_outcomes["address"] = FieldValidationOutcome(
        field_name="address",
        status=addr_status,
        message=addr_msg,
        is_flagged=(addr_status != "valid"),
        flag_reason=addr_msg if addr_status != "valid" else None,
    )
    report.rule_checks.append(
        RuleCheckOutcome(
            rule_code="ADDRESS_COMPLETENESS",
            rule_category="address",
            field_name="address",
            passed=(addr_status == "valid"),
            severity="error" if addr_status == "missing" else ("warning" if addr_status != "valid" else "info"),
            message=addr_msg,
        )
    )

    # 6. OCR Confidence Evaluation (explicitly distinct from format validation)
    for fname, (fval, fconf) in field_values.items():
        if fval and fconf is not None and fconf < confidence_threshold:
            outcome = report.field_outcomes[fname]
            outcome.is_flagged = True
            low_msg = f"Low OCR confidence ({fconf:.1f}% < {confidence_threshold:.0f}% threshold)."
            outcome.flag_reason = f"{outcome.flag_reason} | {low_msg}" if outcome.flag_reason else low_msg
            if outcome.status == "valid":
                outcome.status = "needs_review"
            report.rule_checks.append(
                RuleCheckOutcome(
                    rule_code=f"LOW_OCR_CONF_{fname.upper()}",
                    rule_category="confidence",
                    field_name=fname,
                    passed=False,
                    severity="warning",
                    message=f"{fname.replace('_', ' ').title()}: {low_msg} Value appears '{outcome.status}' by format rules, but requires human verification.",
                )
            )
            report.review_needed = True
            report.review_reasons.append(f"{fname.replace('_', ' ').title()} OCR confidence {fconf:.1f}%")

    # 7. Cross-Document Consistency Validation (when multiple docs share application_id)
    has_cross_mismatch = False
    if document.application_id:
        siblings = (
            db.query(Document)
            .filter(
                Document.application_id == document.application_id,
                Document.id != document.id,
            )
            .all()
        )
        for sib in siblings:
            sib_fields = {f.field_name: f.current_value for f in sib.fields}
            # Compare Full Name
            sib_name = sib_fields.get("full_name")
            if name_val and sib_name and _normalize_name(name_val) != _normalize_name(sib_name):
                has_cross_mismatch = True
                msg = f"Cross-document Full Name mismatch with {sib.document_id} ('{name_val}' vs '{sib_name}')."
                report.field_outcomes["full_name"].is_flagged = True
                report.field_outcomes["full_name"].status = "needs_review"
                report.field_outcomes["full_name"].flag_reason = msg
                report.rule_checks.append(
                    RuleCheckOutcome(
                        rule_code="CROSS_DOC_NAME",
                        rule_category="cross_document",
                        field_name="full_name",
                        passed=False,
                        severity="error",
                        message=msg,
                    )
                )
                report.review_reasons.append(msg)

            # Compare Date of Birth
            sib_dob = sib_fields.get("date_of_birth")
            p_cur = parse_supported_date(dob_val)
            p_sib = parse_supported_date(sib_dob)
            if p_cur and p_sib and p_cur != p_sib:
                has_cross_mismatch = True
                msg = f"Cross-document DOB mismatch with {sib.document_id} ({p_cur.isoformat()} vs {p_sib.isoformat()})."
                report.field_outcomes["date_of_birth"].is_flagged = True
                report.field_outcomes["date_of_birth"].status = "needs_review"
                report.field_outcomes["date_of_birth"].flag_reason = msg
                report.rule_checks.append(
                    RuleCheckOutcome(
                        rule_code="CROSS_DOC_DOB",
                        rule_category="cross_document",
                        field_name="date_of_birth",
                        passed=False,
                        severity="error",
                        message=msg,
                    )
                )
                report.review_reasons.append(msg)

            # Compare ID Number if both look like identity docs
            sib_id = sib_fields.get("id_number")
            if (
                id_val
                and sib_id
                and doc_type in {"KYC Application Form", "Identity Card"}
                and sib.document_type in {"KYC Application Form", "Identity Card"}
                and _normalize_id(id_val) != _normalize_id(sib_id)
            ):
                has_cross_mismatch = True
                msg = f"Cross-document ID Number mismatch with {sib.document_id}."
                report.field_outcomes["id_number"].is_flagged = True
                report.field_outcomes["id_number"].status = "needs_review"
                report.field_outcomes["id_number"].flag_reason = msg
                report.rule_checks.append(
                    RuleCheckOutcome(
                        rule_code="CROSS_DOC_ID",
                        rule_category="cross_document",
                        field_name="id_number",
                        passed=False,
                        severity="error",
                        message=msg,
                    )
                )
                report.review_reasons.append(msg)

    # Aggregate flagged fields & overall status
    for fname, outcome in report.field_outcomes.items():
        if outcome.is_flagged:
            report.flagged_fields.append(fname)
            if outcome.flag_reason and outcome.flag_reason not in report.review_reasons:
                report.review_reasons.append(outcome.flag_reason)

    if missing_mandatory:
        report.overall_validation_status = "INCOMPLETE"
        report.processing_status = "pending_review"
        report.review_needed = True
        report.review_priority = "High"
        report.review_category = "incomplete"
    elif has_cross_mismatch:
        report.overall_validation_status = "NEEDS REVIEW"
        report.processing_status = "pending_review"
        report.review_needed = True
        report.review_priority = "High"
        report.review_category = "cross_document_mismatch"
    elif report.flagged_fields or report.review_needed or document.requires_manual_classification:
        report.overall_validation_status = "NEEDS REVIEW"
        report.processing_status = "pending_review"
        report.review_needed = True
        has_invalid = any(o.status == "invalid" for o in report.field_outcomes.values())
        report.review_priority = "High" if (has_invalid or any_blurry_page) else "Medium"
        if any_blurry_page:
            report.review_category = "blurry_scan"
        elif has_invalid:
            report.review_category = "validation_error"
        else:
            report.review_category = "low_confidence"
    else:
        report.overall_validation_status = "APPROVED"
        report.processing_status = "completed"
        report.review_needed = False

    return report
