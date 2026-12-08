from app.services.ocr_service import OCRWord, PageOCRResult
from app.services.extractor import extract_fields_from_pages


def _page(text: str) -> PageOCRResult:
    words = []
    for i, token in enumerate(text.replace("\n", " ").split()):
        words.append(OCRWord(token, 92.0, 5 + i * 8, 5, 7, 8, 1, 1, 1, 1000, 1400))
    return PageOCRResult(1, text, 92.0, words, "test fixture", 1000, 1400)


def test_sroie_style_receipt_extracts_expected_fields():
    text = (
        "BOOK T.A.K (TAMAN DAYA) SDN BHD\n"
        "NO.53 55,57 & 59, JALAN SAGU 18, TAMAN DAYA, 81100 JOHOR BAHRU, JOHOR.\n"
        "Date: 25/12/2018\n"
        "Item 1 9.00\n"
        "TOTAL 9.00"
    )
    fields = extract_fields_from_pages("Receipt", [_page(text)])
    assert fields["merchant_name"].value == "BOOK T.A.K (TAMAN DAYA) SDN BHD"
    assert fields["document_date"].value == "25/12/2018"
    assert "JALAN SAGU 18" in fields["address"].value
    assert fields["total"].value == "9.00"
