from pathlib import Path
import pytest

from app.services.ocr_service import get_ocr_capabilities, run_ocr_on_image
from app.services.extractor import extract_fields_from_pages


def test_synthetic_kyc_form_extracts_labelled_fields():
    caps = get_ocr_capabilities()
    if not caps.get("available") or "eng" not in caps.get("languages", []):
        pytest.skip("Tesseract English traineddata is not installed")
    image = Path(__file__).parent / "fixtures" / "synthetic_kyc_form.webp"
    page = run_ocr_on_image(image, lang="eng")
    fields = extract_fields_from_pages("KYC Application Form", [page])
    assert fields["full_name"].value == "Mira Anand"
    assert fields["date_of_birth"].value == "12-08-1998"
    assert fields["document_date"].value == "08-12-2026"
    assert fields["id_number"].value == "TEST-KYC-482917"
    assert "24 Sample Lake Road" in fields["address"].value
    for key in ("full_name", "date_of_birth", "document_date", "id_number", "address"):
        assert fields[key].bbox_x is not None, f"Expected a real OCR bbox for {key}"
