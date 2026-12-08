from types import SimpleNamespace

import pytest

from app.services.classifier import classify_document


@pytest.mark.parametrize(
    "text,expected",
    [
        ("KYC APPLICATION FORM applicant details date of birth nominee declaration", "KYC Application Form"),
        ("SAMPLE IDENTITY CARD ID NUMBER DATE OF BIRTH GENDER", "Identity Card"),
        ("PAYMENT RECEIPT receipt no transaction id total amount INR", "Receipt"),
        ("OFFICIAL LETTER Dear Sir Subject: Account confirmation Yours faithfully", "Official Letter"),
    ],
)
def test_ps03_document_categories_classify(text, expected):
    page = SimpleNamespace(width=1000, height=1400)
    result = classify_document(text, [page], filename="sample.png")
    assert result.predicted_type == expected
    assert result.confidence is not None
    assert result.confidence > 0


def test_unreadable_document_is_sent_for_manual_classification():
    result = classify_document("", [], filename="unknown.bin")
    assert result.predicted_type == "Unclassified"
    assert result.requires_manual_confirmation is True
