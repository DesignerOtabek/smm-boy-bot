from __future__ import annotations

from decimal import Decimal
from typing import Optional

from config import Settings
from utils.formatting import ce, esc, fmt_money, pro_card
from .base import PaymentGateway, PaymentInitResult


class ManualPaymentGateway(PaymentGateway):
    """PRO HUMO P2P card transfer requiring receipt upload and admin verification."""

    method_name = "manual"

    def __init__(
        self,
        settings: Settings,
        card_number: Optional[str] = None,
        card_holder: Optional[str] = None,
        card_phone: Optional[str] = None,
        support_username: Optional[str] = None,
        note: Optional[str] = None,
    ):
        self.settings = settings
        self.card_number = (card_number if card_number is not None else settings.manual_payment_card).strip()
        self.card_holder = (card_holder if card_holder is not None else settings.manual_payment_holder).strip()
        self.card_phone = (card_phone if card_phone is not None else settings.manual_payment_phone).strip()
        self.support_username = (support_username if support_username is not None else settings.support_username).strip().lstrip("@")
        self.note = (note if note is not None else settings.manual_payment_note).strip()

    def is_available(self) -> bool:
        return bool(self.card_number)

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
                instructions="⚠️ HUMO karta rekvizitlari admin tomonidan sozlanmagan.",
            )

        card_block = pro_card(
            f"{ce('money', '💰')} <b>To'lov summasi:</b>  <code>{fmt_money(amount_uzs)}</code>",
            f"{ce('bolt', '🆔')} <b>To'lov kodi:</b>  <code>{esc(payment_code)}</code>",
            "",
            f"{ce('key', '💳')} <b>Karta raqami:</b>  <code>{esc(self.card_number)}</code>",
            f"{ce('user', '👤')} <b>Karta egasi:</b>  <b>{esc(self.card_holder)}</b>",
            f"{ce('phone', '📞')} <b>Ulangan raqam:</b>  <code>{esc(self.card_phone)}</code>",
        )
        instructions = (
            f"{ce('money', '💳')} <b>HUMO | ASOSIY KARTA</b>\n"
            "<i>Nusxalash uchun karta raqamiga bosing</i>\n\n"
            f"{card_block}\n\n"
            f"{ce('bolt', '💸')} <i>{esc(self.note)}</i>\n\n"
            f"{ce('note', '🧾')} <b>To'lovni amalga oshirgach:</b>\n"
            f"Chekni skrinshot/rasm qilib, pastdagi <b>{ce('ok', '📸')} Chek yuborish</b> tugmasi orqali yuboring. {ce('handshake', '🤝')}\n\n"
            f"{ce('crown', '✉️')} <b>Admin:</b> @{esc(self.support_username)}\n"
            f"{ce('lock', '🔒')} <i>Ma'lumotlarni diqqat bilan tekshirib to'lang.</i>"
        )
        return PaymentInitResult(
            available=True,
            method=self.method_name,
            instructions=instructions,
        )
