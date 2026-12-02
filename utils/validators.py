from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional, Tuple

USERNAME_RE = re.compile(r"^@?[A-Za-z][A-Za-z0-9_]{3,31}$")
URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
GAME_ID_RE = re.compile(r"^[A-Za-z0-9_\-:|() ]{3,64}$")
PROMO_RE = re.compile(r"^[A-Z0-9_-]{3,32}$")


def parse_positive_int(raw: str, min_val: int = 1, max_val: int = 10_000_000) -> Tuple[bool, Optional[int], str]:
    """Validate and parse an integer quantity within bounds."""
    cleaned = (raw or "").strip().replace(" ", "")
    if not cleaned.isdigit():
        return False, None, "❌ Iltimos, faqat butun musbat son kiriting."
    value = int(cleaned)
    if value < min_val or value > max_val:
        return False, None, f"❌ Miqdor {min_val:,} dan {max_val:,} gacha bo'lishi kerak."
    return True, value, ""


def parse_positive_decimal(
    raw: str,
    min_val: Decimal = Decimal("1"),
    max_val: Decimal = Decimal("1000000000"),
) -> Tuple[bool, Optional[Decimal], str]:
    """Validate and parse a decimal monetary amount."""
    cleaned = (raw or "").strip().replace(" ", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return False, None, "❌ Noto'g'ri summa formati. Masalan: <code>50000</code>"
    if value.is_nan() or value.is_infinite():
        return False, None, "❌ Noto'g'ri son kiritildi."
    if value < min_val or value > max_val:
        return False, None, f"❌ Summa {min_val:,.0f} dan {max_val:,.0f} gacha bo'lishi kerak."
    return True, value.quantize(Decimal("0.01")), ""


def validate_promo_code(raw: str) -> Tuple[bool, str, str]:
    """Validate promo code syntax (uppercase alphanumeric, 3-32 chars)."""
    cleaned = (raw or "").strip().upper()
    if not PROMO_RE.match(cleaned):
        return (
            False,
            "",
            "❌ Promo-kod faqat lotin harflari, raqamlar, '-' yoki '_' dan iborat (3-32 belgi) bo'lishi kerak.",
        )
    return True, cleaned, ""


def validate_target_input(raw: str, input_type: str = "text") -> Tuple[bool, str, str]:
    """Validate order target input based on product input_type."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return False, "", "❌ Ma'lumot bo'sh bo'lishi mumkin emas."
    if len(cleaned) > 255:
        return False, "", "❌ Kiritilgan matn juda uzun (maksimal 255 belgi)."

    if input_type == "username":
        if not USERNAME_RE.match(cleaned):
            return False, "", "❌ Noto'g'ri Telegram username. Masalan: <code>@username</code>"
        normalized = cleaned if cleaned.startswith("@") else f"@{cleaned}"
        return True, normalized, ""

    if input_type == "url":
        if not URL_RE.match(cleaned):
            return False, "", "❌ To'g'ri havola (URL) kiriting. Masalan: <code>https://t.me/...</code>"
        return True, cleaned, ""

    if input_type == "game_id":
        if not GAME_ID_RE.match(cleaned):
            return False, "", "❌ Noto'g'ri o'yin ID formati. Raqam va harflardan foydalaning (3-64 belgi)."
        return True, cleaned, ""

    if input_type == "email":
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
            return False, "", "❌ To'g'ri email manzil kiriting."
        return True, cleaned, ""

    if len(cleaned) < 2:
        return False, "", "❌ Kamida 2 ta belgi kiriting."
    return True, cleaned, ""
