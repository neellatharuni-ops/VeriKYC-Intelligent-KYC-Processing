"""Configurable document-specific structured field extraction with real OCR bounding-box mapping."""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import re

from .ocr_service import OCRWord, PageOCRResult


@dataclass
class ExtractedFieldCandidate:
    field_name: str
    value: Optional[str]
    confidence: Optional[float]  # Real OCR word confidence mean, or None if unavailable
    page_number: Optional[int]
    bbox_x: Optional[float]
    bbox_y: Optional[float]
    bbox_w: Optional[float]
    bbox_h: Optional[float]


# Configurable label-driven rules per document category (supports future Indian docs / Telugu labels)
DOCUMENT_EXTRACTION_RULES: Dict[str, Dict[str, List[str]]] = {
    "KYC Application Form": {
        "full_name": [
            r"(?:full\s*name|applicant\s*name|customer\s*name|name\s*of\s*applicant|పేరు|పూర్తి\s*పేరు|దరఖాస్తుదారుని\s*పేరు|దరఖాస్తుదారుని\s*పూర్తి\s*పేరు)\s*[:\-]?\s*(.+)",
            r"(?:name)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{2,60})",
        ],
        "date_of_birth": [
            r"(?:date\s*of\s*birth|d\.?\s*o\.?\s*b\.?|birth\s*date|పుట్టిన\s*తేదీ|జన్మ\s*తేదీ)\s*(?:ఏ\.?\s*)?[:\-]?\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "document_date": [
            r"(?:application\s*date|submission\s*date|date\s*of\s*application|date(?!\s*of\s*birth)|దరఖాస్తు\s*తేదీ|తేదీ)\s*[:\-]?\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "id_number": [
            r"(?:test\s*id\s*number|id\s*number|identity\s*number|kyc\s*id|pan\s*number|aadhaar\s*no\.?|document\s*no\.?|గుర్తింపు\s*సంఖ్య|పరీక్ష\s*(?:ఐడి|ఐ\s*డి)\s*నంబర్|ఐడి\s*నంబర్|ఆధార్\s*(?:నంబర్|సంఖ్య))\s*[:\-]?\s*([A-Z0-9\-\s]{5,24})",
        ],
        "address": [
            r"(?:permanent\s*address|residential\s*address|correspondence\s*address|address|నివాస\s*చిరునామా|చిరునామా)\s*[:\-]?\s*(.*)",
        ],
    },
    "Identity Card": {
        "full_name": [
            r"(?:full\s*name|cardholder\s*name|holder\s*name|name|పేరు)\s*[:\-]\s*(.+)",
        ],
        "date_of_birth": [
            r"(?:date\s*of\s*birth|d\.?\s*o\.?\s*b\.?|dob|పుట్టిన\s*తేదీ|జన్మ\s*తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "document_date": [
            r"(?:issue\s*date|issued\s*on|valid\s*from|జారీ\s*తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "id_number": [
            r"(?:id\s*no\.?|id\s*number|card\s*no\.?|card\s*number|uid\s*no\.?|గుర్తింపు\s*సంఖ్య|ఆధార్\s*(?:నంబర్|సంఖ్య))\s*[:\-]\s*([A-Z0-9\-\s]{5,24})",
        ],
        "address": [
            r"(?:address|residence|addr|చిరునామా)\s*[:\-]\s*(.+)",
        ],
    },
    "Receipt": {
        # SROIE receipts use company/date/address/total rather than KYC person fields.
        "merchant_name": [
            r"(?:merchant|company|store|shop|business)\s*(?:name)?\s*[:\-]\s*(.+)",
        ],
        "total": [
            r"(?:grand\s*total|total\s*(?:amount|due|payable)?|amount\s*(?:due|paid|payable)|net\s*total)\s*[:\-]?\s*(?:[A-Z]{0,3}\s*)?([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
        ],
        "full_name": [
            r"(?:received\s*from|customer\s*name|paid\s*by|payer\s*name|name)\s*[:\-]\s*(.+)",
        ],
        "date_of_birth": [
            r"(?:date\s*of\s*birth|dob|పుట్టిన\s*తేదీ|జన్మ\s*తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "document_date": [
            r"(?:receipt\s*date|payment\s*date|transaction\s*date|date|రసీదు\s*తేదీ|తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "id_number": [
            r"(?:receipt\s*no\.?|receipt\s*number|customer\s*id|id\s*number|reference\s*no\.?)\s*[:\-]\s*([A-Z0-9\-\s]{5,24})",
        ],
        "address": [
            r"(?:billing\s*address|customer\s*address|address|చిరునామా)\s*[:\-]\s*(.+)",
        ],
    },
    "Official Letter": {
        "full_name": [
            r"(?:applicant\s*name|resident\s*name|employee\s*name|full\s*name|name)\s*[:\-]\s*(.+)",
            r"certify\s+that\s+(?:mr\.|ms\.|mrs\.)?\s*([A-Z][A-Za-z\s\.]{3,50})",
        ],
        "date_of_birth": [
            r"(?:date\s*of\s*birth|dob|పుట్టిన\s*తేదీ|జన్మ\s*తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "document_date": [
            r"(?:letter\s*date|issue\s*date|dated|date|లేఖ\s*తేదీ|జారీ\s*తేదీ|తేదీ)\s*[:\-]\s*([0-9A-Za-z\/\-\.\s]{6,22})",
        ],
        "id_number": [
            r"(?:ref\s*no\.?|reference\s*no\.?|id\s*number\.?|identity\s*no\.?|customer\s*id)\s*[:.\-]\s*([A-Z0-9\-\s]{5,24})",
        ],
        "address": [
            r"(?:residing\s*at|confirmed\s*address|address|చిరునామా)\s*[:\-]?\s*(.+)",
        ],
    },
}

DEFAULT_RULES = DOCUMENT_EXTRACTION_RULES["KYC Application Form"]

FIELD_STOP_LABELS = (
    "full name", "name", "date of birth", "dob", "d.o.b", "id number", "id no",
    "card no", "receipt no", "address", "permanent address", "gender", "phone",
    "mobile", "email", "signature", "declaration", "amount", "date", "ref", "for ocr benchmarking",
)


def _clean_extracted_value(field_name: str, raw: str) -> str:
    val = re.sub(r"\s+", " ", (raw or "")).strip(" :;,-|\n\r\t")
    # Trim trailing known field labels if OCR merged two columns on one line
    if field_name in {"full_name", "id_number", "date_of_birth", "document_date"}:
        for stop in ("Date of Birth", "DOB", "ID Number", "Address", "Gender", "Phone", "Email"):
            idx = val.lower().find(stop.lower())
            if idx > 2:
                val = val[:idx].strip(" :;,-|")
    if field_name == "id_number":
        # Keep only plausible ID token(s)
        m = re.match(r"^([A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+){0,2})", val)
        if m:
            val = m.group(1).strip()
    if field_name in {"date_of_birth", "document_date"}:
        # Trim anything after a date-like span
        m = re.match(
            r"^(\d{1,4}[\-/\. ]\d{1,2}[\-/\. ]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
            val,
        )
        if m:
            val = m.group(1).strip()
    return val


def _extract_multiline_address(lines: List[str], start_idx: int, first_line_val: str) -> str:
    """Capture continuation lines of an address until the next label or blank line."""
    parts = [first_line_val.strip()] if first_line_val.strip() else []
    for j in range(start_idx + 1, min(start_idx + 4, len(lines))):
        nxt = lines[j].strip()
        if not nxt:
            break
        lowered = nxt.lower()
        if any(lowered.startswith(lbl) for lbl in FIELD_STOP_LABELS):
            break
        if ":" in nxt and len(nxt.split(":", 1)[0]) < 24:
            break
        parts.append(nxt)
    joined = ", ".join(p.rstrip(",") for p in parts if p)
    return re.sub(r"\s+", " ", joined).strip(" ,")


def _find_matching_ocr_words(value: str, page_ocr: PageOCRResult) -> Tuple[Optional[float], Optional[Tuple[float, float, float, float]]]:
    """Match extracted text tokens against real Tesseract OCR words to get genuine confidence & bbox.

    Returns (mean_confidence, normalized_bbox) or (None, None) if no real match exists.
    Never invents confidence or bounding boxes.
    """
    if not value or not page_ocr.words or page_ocr.width <= 0 or page_ocr.height <= 0:
        return None, None

    target_tokens = ["".join(ch.lower() for ch in t if ch.isalnum()) for t in value.split()]
    target_tokens = [t for t in target_tokens if t]
    if not target_tokens:
        return None, None

    words = page_ocr.words
    norm_words = ["".join(ch.lower() for ch in w.text if ch.isalnum()) for w in words]

    best_span: Optional[List[OCRWord]] = None
    best_score = 0

    for i in range(len(words)):
        if not norm_words[i]:
            continue
        if norm_words[i] == target_tokens[0] or target_tokens[0] in norm_words[i]:
            matched: List[OCRWord] = [words[i]]
            t_idx = 1
            j = i + 1
            while j < len(words) and t_idx < len(target_tokens) and j - i <= len(target_tokens) + 5:
                nw = norm_words[j]
                if nw and (nw == target_tokens[t_idx] or target_tokens[t_idx] in nw or nw in target_tokens[t_idx]):
                    matched.append(words[j])
                    t_idx += 1
                j += 1
            if len(matched) > best_score:
                best_score = len(matched)
                best_span = matched
                if best_score == len(target_tokens):
                    break

    if not best_span or best_score == 0:
        return None, None

    confs = [w.confidence for w in best_span if w.confidence is not None]
    mean_conf = round(sum(confs) / len(confs), 2) if confs else None

    min_x = min(w.x for w in best_span)
    min_y = min(w.y for w in best_span)
    max_x = max(w.x + w.w for w in best_span)
    max_y = max(w.y + w.h for w in best_span)

    pw = float(page_ocr.width)
    ph = float(page_ocr.height)
    bbox = (
        round(max(0.0, min_x / pw), 4),
        round(max(0.0, min_y / ph), 4),
        round(min(1.0, max(0.005, (max_x - min_x) / pw)), 4),
        round(min(1.0, max(0.005, (max_y - min_y) / ph)), 4),
    )
    return mean_conf, bbox


def _label_only_value(lines: List[str], field_name: str, line_idx: int) -> Optional[str]:
    """Return a value on the next non-empty line when a form prints label and value separately."""
    aliases = {
        "full_name": ("full name", "applicant name", "customer name", "name of applicant", "పేరు"),
        "date_of_birth": ("date of birth", "birth date", "dob", "d.o.b", "పుట్టిన తేదీ", "జన్మ తేదీ"),
        "document_date": ("application date", "submission date", "date of application", "date:", "date", "దరఖాస్తు తేదీ"),
        "id_number": ("test id number", "id number", "identity number", "kyc id", "document no", "గుర్తింపు సంఖ్య"),
        "address": ("residential address", "permanent address", "correspondence address", "address", "చిరునామా"),
    }
    line = re.sub(r"\s+", " ", lines[line_idx]).strip().lower().rstrip(":-")
    if not any(line == a or line.startswith(a + ":") for a in aliases.get(field_name, ())):
        return None
    # If the label itself contains a colon and value, take that value.
    original = lines[line_idx]
    if ":" in original:
        tail = original.split(":", 1)[1].strip()
        if tail:
            return tail
    for nxt in lines[line_idx + 1:line_idx + 3]:
        candidate = nxt.strip()
        if candidate:
            # Don't consume another field label as a value.
            if any(candidate.lower().rstrip(":-") == a for values in aliases.values() for a in values):
                return None
            return candidate
    return None


def extract_fields_from_pages(
    document_type: str,
    page_results: List[PageOCRResult],
    fallback_texts: Optional[List[str]] = None,
) -> Dict[str, ExtractedFieldCandidate]:
    """Extract structured KYC fields using document-specific rules across all pages."""
    rules = DOCUMENT_EXTRACTION_RULES.get(document_type, DEFAULT_RULES)
    if document_type == "Receipt":
        target_fields = ["merchant_name", "document_date", "address", "total",
                         "full_name", "date_of_birth", "id_number"]
    else:
        target_fields = ["full_name", "date_of_birth", "document_date", "id_number", "address"]
    extracted: Dict[str, ExtractedFieldCandidate] = {}

    for field_name in target_fields:
        patterns = rules.get(field_name, [])
        found_candidate: Optional[ExtractedFieldCandidate] = None

        for idx, page_ocr in enumerate(page_results):
            page_text = page_ocr.text or ""
            if not page_text and fallback_texts and idx < len(fallback_texts):
                page_text = fallback_texts[idx] or ""
            # Tesseract may return Telugu numerals even when the form uses mixed scripts.
            # Normalize numerals for reliable date/ID regex matching; keep original OCR text
            # unchanged for display and preserve the measured OCR word confidence.
            telugu_digits = str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789")
            lines = [line.translate(telugu_digits) for line in page_text.splitlines()]

            for line_idx, line in enumerate(lines):
                for pat in patterns:
                    m = re.search(pat, line, flags=re.IGNORECASE)
                    if not m:
                        continue
                    raw_val = m.group(1) if m.groups() else m.group(0)
                    if field_name == "address":
                        cleaned = _extract_multiline_address(lines, line_idx, raw_val)
                    else:
                        cleaned = _clean_extracted_value(field_name, raw_val)

                    if not cleaned:
                        continue

                    conf, bbox = _find_matching_ocr_words(cleaned, page_ocr)
                    found_candidate = ExtractedFieldCandidate(
                        field_name=field_name,
                        value=cleaned,
                        confidence=conf,
                        page_number=page_ocr.page_number,
                        bbox_x=bbox[0] if bbox else None,
                        bbox_y=bbox[1] if bbox else None,
                        bbox_w=bbox[2] if bbox else None,
                        bbox_h=bbox[3] if bbox else None,
                    )
                    break
                if found_candidate:
                    break
            if not found_candidate:
                for line_idx, line in enumerate(lines):
                    raw_val = _label_only_value(lines, field_name, line_idx)
                    if not raw_val:
                        continue
                    if field_name == "address":
                        cleaned = _extract_multiline_address(lines, line_idx, raw_val)
                    else:
                        cleaned = _clean_extracted_value(field_name, raw_val)
                    if not cleaned:
                        continue
                    conf, bbox = _find_matching_ocr_words(cleaned, page_ocr)
                    found_candidate = ExtractedFieldCandidate(
                        field_name=field_name, value=cleaned, confidence=conf,
                        page_number=page_ocr.page_number,
                        bbox_x=bbox[0] if bbox else None, bbox_y=bbox[1] if bbox else None,
                        bbox_w=bbox[2] if bbox else None, bbox_h=bbox[3] if bbox else None,
                    )
                    break
            if found_candidate:
                break

        # OCR frequently drops punctuation or joins a label and value with irregular spacing.
        # Try a conservative label-prefix fallback without changing field provenance.
        if not found_candidate and field_name in {"full_name", "date_of_birth", "document_date", "id_number", "address"}:
            label_patterns = {
                "full_name": r"^(?:full\\s*name|applicant\\s*name|customer\\s*name|name)\\s+(.{3,70})$",
                "date_of_birth": r"^(?:date\\s*of\\s*birth|birth\\s*date|dob)\\s+([0-9/ .-]{6,22})$",
                "document_date": r"^(?:application\\s*date|document\\s*date|issue\\s*date|date)\\s+([0-9/ .-]{6,22})$",
                "id_number": r"^(?:id\\s*(?:number|no)|identity\\s*number|document\\s*(?:number|no)|uid\\s*(?:number|no))\\s+([A-Z0-9 -]{5,24})$",
                "address": r"^(?:permanent\\s*address|residential\\s*address|address)\\s+(.{8,})$",
            }
            for page_ocr in page_results:
                for line_idx, line in enumerate((page_ocr.text or "").splitlines()):
                    match = re.search(label_patterns[field_name], line.strip(), re.I)
                    if not match:
                        continue
                    raw = match.group(1)
                    cleaned = _extract_multiline_address((page_ocr.text or "").splitlines(), line_idx, raw) if field_name == "address" else _clean_extracted_value(field_name, raw)
                    if cleaned:
                        conf, bbox = _find_matching_ocr_words(cleaned, page_ocr)
                        found_candidate = ExtractedFieldCandidate(field_name, cleaned, conf, page_ocr.page_number,
                            bbox[0] if bbox else None, bbox[1] if bbox else None,
                            bbox[2] if bbox else None, bbox[3] if bbox else None)
                        break
                if found_candidate:
                    break

        # Secondary regex fallback for ID numbers if unlabeled (e.g. standalone Aadhaar/PAN pattern)
        if not found_candidate and field_name == "id_number":
            for page_ocr in page_results:
                txt = page_ocr.text or ""
                m = re.search(r"\b(\d{4}[\s\-]\d{4}[\s\-]\d{4}|[A-Z]{5}\d{4}[A-Z])\b", txt)
                if m:
                    val = m.group(1).strip()
                    conf, bbox = _find_matching_ocr_words(val, page_ocr)
                    found_candidate = ExtractedFieldCandidate(
                        field_name="id_number",
                        value=val,
                        confidence=conf,
                        page_number=page_ocr.page_number,
                        bbox_x=bbox[0] if bbox else None,
                        bbox_y=bbox[1] if bbox else None,
                        bbox_w=bbox[2] if bbox else None,
                        bbox_h=bbox[3] if bbox else None,
                    )
                    break

        # Receipt layouts often omit explicit labels for the merchant and address.
        # Use conservative line heuristics only when the labelled rule did not match.
        if not found_candidate and document_type == "Receipt" and field_name in {"merchant_name", "address", "total"}:
            for page_ocr in page_results:
                lines = [re.sub(r"\s+", " ", x).strip() for x in (page_ocr.text or "").splitlines()]
                lines = [x for x in lines if x]
                candidate_value = None
                candidate_idx = None
                if field_name == "merchant_name":
                    # The merchant is commonly printed in the first few receipt lines.
                    for i, line in enumerate(lines[:5]):
                        low = line.casefold()
                        if (len(line) >= 4 and not re.search(r"\b(?:tel|phone|fax|gst|tax\s*invoice|receipt)\b", low)
                                and not re.search(r"\d{2}[/-]\d{2}[/-]\d{2,4}", line)):
                            candidate_value, candidate_idx = line, i
                            break
                elif field_name == "total":
                    for i, line in enumerate(lines):
                        m = re.search(r"(?:^|\b)(?:grand\s*total|total|amount\s*due|net\s*total)\b[^0-9]{0,18}([0-9][0-9,]*(?:\.[0-9]{1,2})?)", line, re.I)
                        if m:
                            candidate_value, candidate_idx = m.group(1), i
                            break
                elif field_name == "address":
                    for i, line in enumerate(lines):
                        low = line.casefold()
                        if (len(line) >= 12 and (re.search(r"\b(?:road|street|st\.?|jalan|lane|avenue|ave\.?|city|town|district|postcode|\d{5,6})\b", low))
                                and not re.search(r"\b(?:gst|tax|tel|phone|fax)\b", low)):
                            candidate_value, candidate_idx = line, i
                            break
                if candidate_value:
                    conf, bbox = _find_matching_ocr_words(candidate_value, page_ocr)
                    found_candidate = ExtractedFieldCandidate(
                        field_name=field_name, value=candidate_value, confidence=conf,
                        page_number=page_ocr.page_number,
                        bbox_x=bbox[0] if bbox else None, bbox_y=bbox[1] if bbox else None,
                        bbox_w=bbox[2] if bbox else None, bbox_h=bbox[3] if bbox else None,
                    )
                    break

        extracted[field_name] = found_candidate or ExtractedFieldCandidate(
            field_name=field_name,
            value=None,
            confidence=None,
            page_number=None,
            bbox_x=None,
            bbox_y=None,
            bbox_w=None,
            bbox_h=None,
        )

    return extracted
