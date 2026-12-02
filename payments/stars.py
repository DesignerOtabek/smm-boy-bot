from __future__ import annotations

import math
from decimal import Decimal
from typing import Optional

from config import Settings
from .base import PaymentGateway, PaymentInitResult


class TelegramStarsGateway(PaymentGateway):
    """Official Telegram Stars (XTR) payment integration via Bot API send_invoice."""

    method_name = "stars"

    def __init__(self, settings: Settings, stars_to_uzs_rate: Optional[Decimal] = None):
        self.settings = settings
        self.rate = stars_to_uzs_rate or settings.stars_to_uzs_rate

    def is_available(self) -> bool:
        return bool(self.settings.enable_stars_payment and self.rate > 0)

    def uzs_to_stars(self, amount_uzs: Decimal) -> int:
        """Convert UZS amount to integer Telegram Stars (minimum 1 Star)."""
        stars = math.ceil(float(amount_uzs / self.rate))
        return max(1, stars)

    def create_checkout(
        self,
        payment_code: str,
        amount_uzs: Decimal,
        description: str,
        return_url: Optional[str] = None,
    ) -> PaymentInitResult:
        if not self.is_available():
            return PaymentInitResult(
                available=False,
                method=self.method_name,
                instructions="⚠️ Telegram Stars to'lovi hozircha o'chirilgan.",
            )
        stars_count = self.uzs_to_stars(amount_uzs)
        return PaymentInitResult(
            available=True,
            method=self.method_name,
            stars_amount=stars_count,
            instructions=(
                f"⭐ Telegram Stars orqali to'lov: <b>{stars_count} Stars</b>.\n"
                "Quyidagi tugma orqali rasmiy Telegram Stars hisob-fakturasini to'lang."
            ),
            extra={"currency": "XTR", "payload": payment_code, "description": description},
        )
