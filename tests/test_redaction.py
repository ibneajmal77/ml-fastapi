from app.redaction import PiiRedactor


def test_redactor_masks_email_and_phone():
    redactor = PiiRedactor()
    result = redactor.sanitize("Contact me at jane@example.com or 212-555-1212")
    assert "[REDACTED_EMAIL]" in result.text
    assert "[REDACTED_PHONE]" in result.text
    assert "email" in result.redactions
    assert "phone" in result.redactions
