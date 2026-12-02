from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update

from keyboards.inline import force_sub_kb
from services.admin_service import get_setting_value, is_user_admin
from services.subscription_service import get_unsubscribed_channels, list_required_channels
from services.user_service import get_or_create_user
from utils.formatting import ce, pro_card, section_banner
from utils.telegram import edit_or_answer


class AuthAndMaintenanceMiddleware(BaseMiddleware):
    """
    Synchronizes Telegram user (ID + username only, NO phone), blocks banned accounts,
    enforces maintenance mode, and enforces mandatory channel/group subscription.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        session = data.get("session")
        settings = data.get("settings")

        if tg_user is None or session is None or settings is None:
            return await handler(event, data)

        # Unwrap Update -> Message / CallbackQuery when registered on dp.update
        inner_event: TelegramObject = event
        if isinstance(event, Update):
            inner_event = event.message or event.callback_query or event

        full_name = " ".join(filter(None, [tg_user.first_name, tg_user.last_name]))
        db_user, created = await get_or_create_user(
            session=session,
            telegram_id=tg_user.id,
            username=tg_user.username,
            full_name=full_name,
        )
        if created:
            await session.commit()

        data["db_user"] = db_user

        is_admin = await is_user_admin(session, settings, tg_user.id)
        if db_user.is_blocked and not is_admin:
            msg = "🚫 Hisobingiz administrator tomonidan bloklangan."
            if isinstance(inner_event, CallbackQuery):
                await inner_event.answer(msg, show_alert=True)
            elif isinstance(inner_event, Message):
                await inner_event.answer(msg)
            return None

        maintenance = (await get_setting_value(session, "maintenance_mode", "false")).lower() == "true"
        if maintenance and not is_admin:
            msg = "🛠 Botda texnik ishlar olib borilmoqda. Tez orada qaytamiz!"
            if isinstance(inner_event, CallbackQuery):
                await inner_event.answer(msg, show_alert=True)
            elif isinstance(inner_event, Message):
                await inner_event.answer(msg)
            return None

        # Mandatory channel/group subscription check
        is_admin_action = (
            (isinstance(inner_event, Message) and (inner_event.text or "").startswith("/admin"))
            or (isinstance(inner_event, CallbackQuery) and (inner_event.data or "").startswith("admin:"))
        )
        if not is_admin_action:
            if isinstance(inner_event, CallbackQuery) and inner_event.data == "sub:check":
                return await handler(event, data)
            if isinstance(inner_event, Message) and inner_event.successful_payment is not None:
                return await handler(event, data)
            if isinstance(inner_event, (Message, CallbackQuery)):
                bot = data.get("bot")
                missing = await get_unsubscribed_channels(bot, session, tg_user.id)
                if missing:
                    all_active = await list_required_channels(session, active_only=True)
                    card = pro_card(
                        f"{ce('tg', '🔒')} <b>Botdan foydalanish uchun avval obuna bo'ling!</b>",
                        f"{ce('bolt', '▸')} Quyidagi rasmiy kanal va guruhimizga a'zo bo'ling:",
                    )
                    sub_text = (
                        f"{section_banner('MAJBURIY OBUNA', icon='tg')}\n\n"
                        f"{card}\n\n"
                        f"{ce('ok', '▸')} <i>A'zo bo'lgach, <b>Obunani tekshirish</b> tugmasini bosing:</i>"
                    )
                    kb_channels = all_active or missing
                    if isinstance(inner_event, CallbackQuery) and inner_event.message:
                        await edit_or_answer(inner_event.message, sub_text, force_sub_kb(kb_channels))
                        await inner_event.answer("⚠️ Avval kanal va guruhga obuna bo'ling!", show_alert=True)
                    elif isinstance(inner_event, Message):
                        await edit_or_answer(inner_event, sub_text, force_sub_kb(kb_channels))
                    return None

        return await handler(event, data)
