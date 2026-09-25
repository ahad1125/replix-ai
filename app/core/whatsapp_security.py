import hmac
import hashlib
from app.core.config import settings


def verify_whatsapp_signature(raw_body: bytes, signature_header: str | None ) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    
    expected_signature = signature_header.removeprefix("sha256=")
    computed = hmac.new(
        settings.whatsapp_app_secret.encode(),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    
    return hmac.compare_digest(computed, expected_signature)
    