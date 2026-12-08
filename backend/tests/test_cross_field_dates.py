from types import SimpleNamespace

from app.services.validation import run_validation_engine


def test_document_date_cannot_precede_date_of_birth():
    doc = SimpleNamespace(document_type="KYC Application Form", application_id=None)
    values = {
        "full_name": ("Mira Anand", 98.0),
        "date_of_birth": ("12-08-1998", 98.0),
        "document_date": ("08-12-1990", 98.0),
        "id_number": ("TEST-KYC-482917", 98.0),
        "address": ("24 Sample Lake Road, Demo Nagar, Hyderabad", 98.0),
    }
    report = run_validation_engine(None, doc, values)
    assert report.field_outcomes["date_of_birth"].status == "invalid"
    assert any(rule.rule_code == "CROSS_DATE_DOB_AFTER_DOCUMENT" for rule in report.rule_checks)
    assert report.review_needed is True
