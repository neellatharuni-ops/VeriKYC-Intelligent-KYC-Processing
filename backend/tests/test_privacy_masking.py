from app.services.masking import redact_sensitive_text_for_log, mask_id_number


def test_redacts_aadhaar_like_and_long_numeric_values():
    value = redact_sensitive_text_for_log("Aadhaar 1234 5678 9012 PAN ABCDE1234F ref 998877665544")
    assert "1234 5678 9012" not in value
    assert "ABCDE1234F" not in value
    assert "998877665544" not in value


def test_masks_id_field_by_default():
    assert mask_id_number("TEST-KYC-482917") == "XXXX-XXX-XX2917"


def test_redacts_labelled_synthetic_ids_and_phone_numbers():
    value = redact_sensitive_text_for_log(
        "TEST ID NUMBER TEST-KYC-482917; Mobile Number: 9876543210"
    )
    assert "TEST-KYC-482917" not in value
    assert "9876543210" not in value
    assert "[REDACTED_PHONE]" in value
