import re

def normalize_phone(raw: str) -> str:
    
    """
    Normalizes a phone string to plain digits.
    """
    
    if not raw:
        return ""
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if digits.startswith("+"):
        digits = digits[1:]
    return digits
    