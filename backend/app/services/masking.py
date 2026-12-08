"""Privacy and sensitive data masking utilities."""
import re
from typing import Optional


def mask_id_number(value: Optional[str], visible_tail: int = 4) -> Optional[str]:
    """Mask an identity number, keeping only the last `visible_tail` alphanumeric chars."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return ""
    alnum_chars = [c for c in text if c.isalnum()]
    if len(alnum_chars) <= visible_tail:
        return "X" * len(text)

    # Preserve separators like '-' or ' ' while masking everything except last N alnum chars
    total_alnum = len(alnum_chars)
    cutoff = total_alnum - visible_tail
    seen = 0
    out = []
    for ch in text:
        if ch.isalnum():
            if seen < cutoff:
                out.append("X")
            else:
                out.append(ch)
            seen += 1
        else:
            out.append(ch)
    return "".join(out)


def mask_field_value(field_name: str, value: Optional[str], mask_sensitive: bool = True) -> Optional[str]:
    """Apply masking rules by field name when mask_sensitive is enabled."""
    if value is None or not mask_sensitive:
        return value
    if field_name == "id_number":
        return mask_id_number(value)
    return value


def redact_sensitive_text_for_log(text: str) -> str:
    """Redact potential ID patterns before any diagnostic logging."""
    if not text:
        return ""
    # Mask 12-digit numbers, PAN-like codes, or long numeric strings
    text = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "XXXX-XXXX-XXXX", text)
    text = re.sub(r"\b[A-Z]{5}\d{4}[A-Z]\b", "XXXXX0000X", text)
    text = re.sub(r"\b\d{6,}\b", "[REDACTED_NUM]", text)
    return text
