from __future__ import annotations

import logging
from decimal import Decimal
from typing import Iterable, Optional

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import Admin, Order, Payment, Product, User
from keyboards.admin_kb import admin_order_actions_kb
from utils.formatting import esc, fmt_money, order_status_badge, pro_card

logger = logging.getLogger(__name__)


class NotificationService:
    """Sends automatic Uzbek notifications to users and authorized admins."""

    def __init__(self, bot: Optional[Bot], settings: Settings):
        self.bot = bot
        self.settings = settings

    async def send_to_user(
        self,
        telegram_id: int,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
    ) -> bool:
        if not self.bot:
            return False
        try:
            await self.bot.send_message(
                chat_id=telegram_id,
                text=text,
                parse_mode="HTML",
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
            return True
        except Exception as exc:
            logger.warning("Failed to send notification to user %s: %s", telegram_id, exc)
            return False

    async def get_admin_telegram_ids(self, session: AsyncSession) -> list[int]:
        rows = (await session.scalars(select(Admin.telegram_id).where(Admin.is_active.is_(True)))).all()
        merged = set(self.settings.admin_ids) | set(rows)
        return sorted(merged)

    async def notify_admins(
        self,
        session: AsyncSession,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        photo_file_id: Optional[str] = None,
    ) -> None:
        if not self.bot:
            return
        admin_ids = await self.get_admin_telegram_ids(session)
        for admin_id in admin_ids:
            try:
                if photo_file_id:
                    await self.bot.send_photo(
                        chat_id=admin_id,
                        photo=photo_file_id,
                        caption=text,
                        parse_mode="HTML",
                        reply_markup=reply_markup,
                    )
                else:
                    await self.bot.send_message(
                        chat_id=admin_id,
                        text=text,
                        parse_mode="HTML",
                        reply_markup=reply_markup,
                        disable_web_page_preview=True,
                    )
            except Exception as exc:
                logger.warning("Failed to notify admin %s: %s", admin_id, exc)

    async def notify_payment_success(self, user: User, payment: Payment) -> None:
        purpose_label = "Balans to'ldirish" if payment.purpose == "balance_topup" else "Buyurtma to'lovi"
        card = pro_card(
            f"◈ <b>To'lov kodi:</b>  <code>{esc(payment.payment_code)}</code>",
            f"◈ <b>Maqsad:</b>  {purpose_label}",
            f"◈ <b>Summa:</b>  <code>{fmt_money(payment.amount, payment.currency)}</code>",
            f"◈ <b>Joriy balans:</b>  <code>{fmt_money(user.balance)}</code>",
        )
        text = f"⚡ <b>TO'LOV TASDIQLANDI!</b>\n\n{card}"
        await self.send_to_user(user.telegram_id, text)

    async def notify_new_order(self, session: AsyncSession, user: User, order: Order, product_name: str) -> None:
        user_card = pro_card(
            f"📦 Buyurtma ID: <code>{esc(order.order_code)}</code>",
            f"🛍 Xizmat: <b>{esc(product_name)}</b>",
            f"🔢 Miqdor: <b>{order.quantity:,}</b>   •   💰 Summa: <b>{fmt_money(order.total_amount)}</b>",
            f"🎯 Manzil: <code>{esc(order.target_input)}</code>",
            f"📌 Holat: {order_status_badge(order.status)}",
        )
        user_text = (
            "⚡ <b>YANGI BUYURTMA QABUL QILINDI!</b>\n\n"
            f"{user_card}\n\n"
            "⏳ Buyurtmangiz bajarilishi bilan bot orqali xabar beramiz."
        )
        await self.send_to_user(user.telegram_id, user_text)

        uname = f"@{esc(user.username)}" if user.username else f"ID: {user.telegram_id}"
        admin_card = pro_card(
            f"👤 Mijoz: {uname} (<code>{user.telegram_id}</code>)",
            f"📦 Buyurtma: <code>{esc(order.order_code)}</code>",
            f"🛍 Xizmat: <b>{esc(product_name)}</b>",
            f"🔢 Miqdor: <b>{order.quantity:,}</b>   •   💰 Summa: <b>{fmt_money(order.total_amount)}</b>",
            f"🎯 Manzil: <code>{esc(order.target_input)}</code>",
            f"📌 Holat: {order_status_badge(order.status)}",
        )
        admin_text = (
            "🔔 <b>YANGI BUYURTMA KELDI!</b>\n\n"
            f"{admin_card}\n\n"
            "👇 Bajarganingizdan so'ng <b>✅ Completed</b> tugmasini bosing — mijozga avtomatik xabar ketadi:"
        )
        await self.notify_admins(session, admin_text, reply_markup=admin_order_actions_kb(order))

    async def notify_order_status_changed(self, user: User, order: Order, note: str = "") -> None:
        note_block = f"\n💬 Izoh: <i>{esc(note)}</i>" if note else ""
        header = (
            "✅ <b>BUYURTMANGIZ BAJARILDI!</b>"
            if order.status == "Completed"
            else "💠 <b>BUYURTMA HOLATI YANGILANDI</b>"
        )
        card = pro_card(
            f"📦 Buyurtma ID: <code>{esc(order.order_code)}</code>",
            f"🎯 Manzil: <code>{esc(order.target_input)}</code>",
            f"🔢 Miqdor: <b>{order.quantity:,}</b>",
            f"📌 Holat: {order_status_badge(order.status)}",
        )
        text = f"{header}\n\n{card}{note_block}"
        await self.send_to_user(user.telegram_id, text)

    async def notify_refund(self, user: User, order: Order, amount: Decimal) -> None:
        text = (
            "🔄 <b>MABLAG' QAYTARILDI (REFUND)</b>\n\n"
            f"🔹 Buyurtma ID: <code>{esc(order.order_code)}</code>\n"
            f"💰 Qaytarilgan summa: <b>{fmt_money(amount)}</b>\n"
            f"💳 Joriy balans: <b>{fmt_money(user.balance)}</b>"
        )
        await self.send_to_user(user.telegram_id, text)

    async def notify_promo_activated(self, user: User, code: str, reward_text: str) -> None:
        text = (
            "🎟 <b>PROMO-KOD FAOLLASHTIRILDI!</b>\n\n"
            f"🔹 Kod: <code>{esc(code)}</code>\n"
            f"🎁 Bonus: <b>{esc(reward_text)}</b>\n"
            f"💳 Joriy balans: <b>{fmt_money(user.balance)}</b>"
        )
        await self.send_to_user(user.telegram_id, text)

    async def notify_referral_bonus(self, referrer: User, bonus: Decimal, invited_username: Optional[str]) -> None:
        who = f"@{esc(invited_username)}" if invited_username else "Do'stingiz"
        text = (
            "👥 <b>REFERAL BONUSI BERILDI!</b>\n\n"
            f"🎉 {who} birinchi muvaffaqiyatli buyurtmani amalga oshirdi.\n"
            f"💰 Hisobingizga qo'shildi: <b>+{fmt_money(bonus)}</b>\n"
            f"💳 Joriy balans: <b>{fmt_money(referrer.balance)}</b>"
        )
        await self.send_to_user(referrer.telegram_id, text)
