from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from handlers.states import SupportFlow
from keyboards.inline import back_to_menu_kb, cancel_fsm_kb, support_menu_kb
from services.admin_service import get_setting_value
from services.notification_service import NotificationService
from utils.formatting import ce, esc, pro_card, section_banner

router = Router(name="support")


@router.callback_query(F.data == "menu:support")
async def cb_support(callback: CallbackQuery, session: AsyncSession, settings: Settings) -> None:
    support_username = await get_setting_value(session, "support_username", settings.support_username)
    news_url = await get_setting_value(session, "promo_channel_url", "https://t.me/smm_boy")
    group_url = await get_setting_value(session, "discussion_group_url", "https://t.me/smm_boy_group")
    card = pro_card(
        f"{ce('tg', '📢')} <b>NEWS CHANNEL:</b>  @smm_boy",
        f"{ce('chat', '💬')} <b>DISCUSSION GROUP:</b>  @smm_boy_group",
        f"{ce('crown', '👑')} <b>BOT OWNER:</b>  @{esc(support_username.lstrip('@'))}",
        f"{ce('bolt', '⏰')} <b>Ish vaqti:</b>  24/7",
    )
    text = (
        f"{section_banner('RASMIY ALOQA VA KANALLAR', 'Yangiliklar va yordam markazi', icon='crown')}\n\n"
        f"{card}\n\n"
        f"{ce('note', '▸')} <i>Kerakli bo'limni tanlang yoki bot orqali murojaat yuboring:</i>"
    )
    await edit_or_answer(callback, text, support_menu_kb(support_username, news_url, group_url))
    await callback.answer()


@router.callback_query(F.data == "support:ticket")
async def cb_support_ticket(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SupportFlow.waiting_message)
    await edit_or_answer(
        callback,
        "✉️ Murojaat matnini yuboring (buyurtma ID si bo'lsa, uni ham yozing):",
        cancel_fsm_kb(),
    )
    await callback.answer()


@router.message(SupportFlow.waiting_message)
async def msg_support_ticket(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    body = (message.text or "").strip()
    if len(body) < 5:
        await message.answer("❌ Murojaat matni juda qisqa (kamida 5 ta belgi).", reply_markup=cancel_fsm_kb())
        return

    await state.clear()
    notifier = NotificationService(bot, settings)
    uname = f"@{esc(db_user.username)}" if db_user.username else f"ID: {db_user.telegram_id}"
    admin_msg = (
        "📩 <b>YANGI MUROJAAT (SUPPORT)</b>\n\n"
        f"👤 Foydalanuvchi: {uname} (<code>{db_user.telegram_id}</code>)\n"
        f"💬 Xabar:\n<i>{esc(body)}</i>"
    )
    await notifier.notify_admins(session, admin_msg)
    await message.answer(
        "✅ Murojaatingiz administratorlarga yuborildi! Tez orada siz bilan bog'lanamiz.",
        reply_markup=back_to_menu_kb(),
    )
