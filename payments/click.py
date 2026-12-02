from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional
from urllib.parse import urlencode

from config import Settings
from utils.security import verify_click_signature
from .base import PaymentGateway, PaymentInitResult


class ClickGateway(PaymentGateway):
    """Official Click.uz Merchant API integration."""

    method_name = "click"
    CHECKOUT_URL = "https://my.click.uz/services/pay"

    def __init__(self, settings: Settings):
        self.settings = settings

    def is_available(self) -> bool:
        return self.settings.is_click_configured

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
                    "⚠️ Click.uz to'lov tizimi hali sozlanmagan.\n"
                    ".env faylida CLICK_MERCHANT_ID, CLICK_SERVICE_ID va CLICK_SECRET_KEY ni kiriting."
                ),
            )

        params: Dict[str, Any] = {
            "service_id": self.settings.click_service_id,
            "merchant_id": self.settings.click_merchant_id,
            "amount": f"{amount_uzs:.2f}",
            "transaction_param": payment_code,
        }
        if return_url:
            params["return_url"] = return_url

        url = f"{self.CHECKOUT_URL}?{urlencode(params)}"
        return PaymentInitResult(
            available=True,
            method=self.method_name,
            payment_url=url,
            instructions=(
                "🔷 <b>Click.uz</b> orqali to'lash uchun quyidagi rasmiy havolaga o'ting.\n"
                "To'lov tasdiqlangach balansingiz / buyurtmangiz avtomatik yangilanadi."
            ),
        )

    def verify_callback(self, data: Dict[str, Any]) -> bool:
        """Verify Click prepare/complete callback MD5 signature."""
        if not self.is_available():
            return False
        return verify_click_signature(
            click_trans_id=str(data.get("click_trans_id", "")),
            service_id=str(data.get("service_id", "")),
            secret_key=self.settings.click_secret_key,
            merchant_trans_id=str(data.get("merchant_trans_id", "")),
            merchant_prepare_id=str(data.get("merchant_prepare_id", "")) if data.get("merchant_prepare_id") is not None else None,
            amount=str(data.get("amount", "")),
            action=str(data.get("action", "")),
            sign_time=str(data.get("sign_time", "")),
            received_sign=str(data.get("sign_string", "")),
        )
