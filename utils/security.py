from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid


def generate_order_code() -> str:
    """Generate a unique human-friendly order code like SMM-8F3A9C."""
    return f"SMM-{secrets.token_hex(3).upper()}"


def generate_payment_code() -> str:
    """Generate a unique payment reference code like PAY-4D91E2."""
    return f"PAY-{secrets.token_hex(3).upper()}"


def generate_referral_code(telegram_id: int) -> str:
    """Generate a deterministic-prefix + random referral code."""
    suffix = secrets.token_hex(3).upper()
    return f"REF{str(telegram_id)[-4:]}{suffix}"


def generate_idempotency_key(*parts: str) -> str:
    """Create a collision-resistant idempotency key."""
    raw = "|".join(parts) + "|" + uuid.uuid4().hex
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def mask_secret(value: str | None) -> str:
    """Mask API keys/secrets safely for UI display."""
    if not value:
        return "Sozlanmagan"
    cleaned = value.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


def verify_click_signature(
    click_trans_id: str,
    service_id: str,
    secret_key: str,
    merchant_trans_id: str,
    merchant_prepare_id: str | None,
    amount: str,
    action: str,
    sign_time: str,
    received_sign: str,
) -> bool:
    """Verify official Click.uz MD5 callback signature using constant-time compare."""
    prepare_part = merchant_prepare_id if str(action) == "1" and merchant_prepare_id is not None else ""
    payload = (
        f"{click_trans_id}{service_id}{secret_key}"
        f"{merchant_trans_id}{prepare_part}{amount}{action}{sign_time}"
    )
    expected = hashlib.md5(payload.encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected.lower(), (received_sign or "").lower())
