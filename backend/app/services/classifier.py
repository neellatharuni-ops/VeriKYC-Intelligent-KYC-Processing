"""Document classification service using OCR text, keywords, and layout signals."""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import re

from .preprocessing import PreprocessedPageResult

CATEGORIES = [
    "KYC Application Form",
    "Identity Card",
    "Receipt",
    "Official Letter",
]

CATEGORY_KEYWORDS: Dict[str, List[Tuple[str, float]]] = {
    "KYC Application Form": [
        ("kyc application", 4.0),
        ("application form", 3.5),
        ("know your customer", 3.5),
        ("account opening", 2.5),
        ("applicant details", 2.5),
        ("declaration", 2.0),
        ("permanent address", 2.0),
        ("correspondence address", 2.0),
        ("customer signature", 2.0),
        ("nominee", 1.5),
        ("occupation", 1.5),
        ("date of birth", 1.2),
    ],
    "Identity Card": [
        ("identity card", 4.0),
        ("id card", 3.5),
        ("resident", 2.0),
        ("date of birth", 2.0),
        ("dob", 1.8),
        ("gender", 2.0),
        ("male", 1.2),
        ("female", 1.2),
        ("valid thru", 2.0),
        ("issued by", 1.8),
        ("unique id", 2.5),
        ("card number", 2.5),
        ("id number", 1.8),
    ],
    "Receipt": [
        ("receipt", 4.0),
        ("payment receipt", 4.5),
        ("transaction id", 3.0),
        ("amount paid", 3.0),
        ("total amount", 2.5),
        ("invoice", 2.5),
        ("paid by", 2.0),
        ("receipt no", 3.5),
        ("receipt date", 3.0),
        ("rs.", 1.5),
        ("inr", 1.5),
        ("fee", 1.5),
    ],
    "Official Letter": [
        ("dear sir", 3.0),
        ("dear madam", 3.0),
        ("to whomsoever", 3.5),
        ("subject:", 3.0),
        ("ref:", 2.5),
        ("reference no", 2.5),
        ("official letter", 4.0),
        ("certificate", 2.0),
        ("sincerely", 2.5),
        ("yours faithfully", 3.0),
        ("authorized signatory", 2.5),
        ("this is to certify", 3.5),
        ("address proof", 2.5),
    ],
}


@dataclass
class ClassificationResult:
    predicted_type: str
    confidence: Optional[float]
    requires_manual_confirmation: bool
    scores: Dict[str, float]
    rationale: str


def classify_document(
    full_text: str,
    pages: List[PreprocessedPageResult],
    filename: str = "",
) -> ClassificationResult:
    """Classify document type using OCR text, keywords, and basic page geometry signals."""
    normalized_text = re.sub(r"\s+", " ", (full_text or "").lower()).strip()
    if not normalized_text:
        return ClassificationResult(
            predicted_type="Unclassified",
            confidence=None,
            requires_manual_confirmation=True,
            scores={c: 0.0 for c in CATEGORIES},
            rationale="No readable text available for automatic classification.",
        )

    scores: Dict[str, float] = {cat: 0.0 for cat in CATEGORIES}
    matched_signals: Dict[str, List[str]] = {cat: [] for cat in CATEGORIES}

    for cat, kw_list in CATEGORY_KEYWORDS.items():
        for kw, weight in kw_list:
            if kw in normalized_text:
                scores[cat] += weight
                matched_signals[cat].append(kw)

    # Layout / structural signals from page geometry and line structure
    if pages:
        first_page = pages[0]
        if first_page.height > 0:
            aspect = first_page.width / float(first_page.height)
            # Landscape / card-like aspect ratio favors Identity Card
            if 1.25 <= aspect <= 2.1 and len(pages) == 1:
                scores["Identity Card"] += 2.2
                matched_signals["Identity Card"].append("card_aspect_ratio")
            # Portrait multi-line document favors forms or letters
            elif aspect < 0.95:
                scores["KYC Application Form"] += 0.6
                scores["Official Letter"] += 0.6

        line_count = len([ln for ln in (full_text or "").splitlines() if ln.strip()])
        if line_count >= 14:
            scores["KYC Application Form"] += 0.8
        if len(pages) > 1:
            scores["KYC Application Form"] += 1.2

    # Gentle filename hint (secondary to text)
    fname = (filename or "").lower()
    if "kyc" in fname or "form" in fname:
        scores["KYC Application Form"] += 0.8
    elif "id" in fname or "card" in fname:
        scores["Identity Card"] += 0.8
    elif "receipt" in fname or "bill" in fname:
        scores["Receipt"] += 0.8
    elif "letter" in fname:
        scores["Official Letter"] += 0.8

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_cat, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0

    if top_score <= 0.5:
        return ClassificationResult(
            predicted_type="Unclassified",
            confidence=None,
            requires_manual_confirmation=True,
            scores=scores,
            rationale="Insufficient keyword or layout evidence for automatic classification.",
        )

    total_positive = sum(max(0.0, s) for s in scores.values())
    margin = top_score - second_score
    raw_conf = ((top_score / total_positive) * 70.0 + min(30.0, margin * 8.0)) if total_positive > 0 else 0.0
    confidence = round(min(98.0, max(25.0, raw_conf)), 1)
    requires_manual = confidence < 65.0 or margin < 1.5

    signals_str = ", ".join(matched_signals[top_cat][:4]) or "layout signals"
    rationale = f"Matched {top_cat} signals ({signals_str})."

    return ClassificationResult(
        predicted_type=top_cat,
        confidence=confidence,
        requires_manual_confirmation=requires_manual,
        scores={k: round(v, 2) for k, v in scores.items()},
        rationale=rationale,
    )
