from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from handlers.common import edit_or_answer
from keyboards.inline import profile_menu_kb
from services.user_service import get_user_referral_count
from utils.formatting import ce, esc, fmt_datetime, fmt_money, pro_card, section_banner

router = Router(name="profile")


@router.callback_query(F.data == "menu:profile")
async def cb_profile(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ref_count = await get_user_referral_count(session, db_user.id)
    uname = f"@{esc(db_user.username)}" if db_user.username else "Kiritilmagan"

    # Strictly NO phone number requested or displayed!
    card = pro_card(
        f"{ce('user', '◈')} <b>Telegram ID:</b>  <code>{db_user.telegram_id}</code>",
        f"{ce('tg', '◈')} <b>Username:</b>  <b>{uname}</b>",
        f"{ce('money', '💳')} <b>Joriy balans:</b>  <code>{fmt_money(db_user.balance)}</code>",
        f"{ce('rocket', '◈')} <b>Buyurtmalar:</b>  <b>{db_user.total_orders} ta</b>  ({ce('ok', '✅')} {db_user.completed_orders})",
        f"{ce('handshake', '◈')} <b>Taklif qilinganlar:</b>  <b>{ref_count} ta</b>",
        f"{ce('bolt', '◈')} <b>Ro'yxatdan o'tgan:</b>  <i>{fmt_datetime(db_user.created_at)}</i>",
    )
    text = (
        f"{section_banner('MENING PROFILIM', 'Shaxsiy kabinet va hisob ma`lumotlari', icon='user')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '▸')} <i>Hisobingizni to'ldirish yoki tarixni ko'rish uchun tugmalardan foydalaning:</i>"
    )
    await edit_or_answer(callback, text, profile_menu_kb())
    await callback.answer()
