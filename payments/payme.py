from __future__ import annotations

import base64
import hmac
from decimal import Decimal
from typing import Optional

from config import Settings
from .base import PaymentGateway, PaymentInitResult


class PaymeGateway(PaymentGateway):
    """Official Payme (Paycom) Merchant API integration."""

    method_name = "payme"

    def __init__(self, settings: Settings):
        self.settings = settings

    def is_available(self) -> bool:
        return self.settings.is_payme_configured

    @property
    def checkout_base_url(self) -> str:
        return "https://test.paycom.uz" if self.settings.payme_test_mode else "https://checkout.paycom.uz"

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
                instructions=(
                    "⚠️ Payme.uz to'lov tizimi hali sozlanmagan.\n"
                    ".env faylida PAYME_MERCHANT_ID va PAYME_SECRET_KEY ni kiriting."
                ),
            )

        # Payme expects amount in tiyin (1 UZS = 100 tiyin)
        amount_tiyin = int((amount_uzs * Decimal("100")).to_integral_value())
        parts = [
            f"m={self.settings.payme_merchant_id}",
            f"ac.payment_code={payment_code}",
            f"a={amount_tiyin}",
            "l=uz",
        ]
        if return_url:
            parts.append(f"c={return_url}")
        encoded = base64.b64encode(";".join(parts).encode("utf-8")).decode("ascii")
        url = f"{self.checkout_base_url}/{encoded}"

        return PaymentInitResult(
            available=True,
            method=self.method_name,
            payment_url=url,
            instructions=(
                "💠 <b>Payme</b> orqali to'lash uchun quyidagi rasmiy havolaga o'ting.\n"
                "To'lov Payme serveri tomonidan tasdiqlangach avtomatik qabul qilinadi."
            ),
        )

    def verify_basic_auth(self, authorization_header: str) -> bool:
        """Verify incoming Payme JSON-RPC Basic Authorization header (`Paycom:<SECRET_KEY>`)."""
        if not self.is_available() or not authorization_header:
            return False
        if not authorization_header.startswith("Basic "):
            return False
        try:
            b64_token = authorization_header.split(" ", 1)[1].strip()
            decoded = base64.b64decode(b64_token).decode("utf-8")
            login, password = decoded.split(":", 1)
            return login == "Paycom" and hmac.compare_digest(password, self.settings.payme_secret_key)
        except Exception:
            return False
