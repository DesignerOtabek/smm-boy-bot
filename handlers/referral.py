from __future__ import annotations

from urllib.parse import quote

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from keyboards.inline import referral_menu_kb
from services.admin_service import get_setting_value
from services.referral_service import get_user_referral_stats
from utils.formatting import ce, esc, fmt_money, pro_card, section_banner

router = Router(name="referral")


@router.callback_query(F.data == "menu:referral")
async def cb_referral(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    stats = await get_user_referral_stats(session, db_user.id)
    bonus_uzs = await get_setting_value(session, "referral_bonus_uzs", str(settings.referral_bonus_uzs))
    min_order_uzs = await get_setting_value(session, "referral_min_order_uzs", str(settings.referral_min_order_uzs))

    ref_link = f"https://t.me/{settings.bot_username}?start=ref_{db_user.referral_code}"
    share_text = quote(
        f"⚡ SMM BOY — Telegram Stars, Gift, Premium va SMM xizmatlar! "
        f"Mening havolam orqali kiring: {ref_link}"
    )
    share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={share_text}"

    how_card = pro_card(
        f"{ce('share', '1️⃣')} Shaxsiy havolangizni do'stingizga yuboring",
        f"{ce('rocket', '2️⃣')} Do'stingiz kamida <code>{fmt_money(min_order_uzs)}</code> lik xaridni amalga oshirsin",
        f"{ce('money', '3️⃣')} Sizning balansingizga avtomatik <b>+{fmt_money(bonus_uzs)}</b> bonus beriladi!",
    )
    stats_card = pro_card(
        f"{ce('people', '◈')} <b>Taklif qilinganlar:</b>  <b>{stats['total_invited']} ta</b>",
        f"{ce('ok', '◈')} <b>Bonus olinganlar:</b>  <b>{stats['rewarded_count']} ta</b>",
        f"{ce('money', '💰')} <b>Jami daromadingiz:</b>  <code>{fmt_money(stats['total_earned'])}</code>",
    )
    text = (
        f"{section_banner('REFERAL HAMKORLIK', 'Do`stlarni taklif qiling va daromad oling', icon='handshake')}\n\n"
        f"{ce('bolt', '🔗')} <b>Shaxsiy havolangiz (nusxalash uchun bosing):</b>\n<code>{esc(ref_link)}</code>\n\n"
        f"{how_card}\n\n"
        f"{ce('crown', '📊')} <b>Statistikangiz:</b>\n{stats_card}"
    )
    await edit_or_answer(callback, text, referral_menu_kb(share_url))
    await callback.answer()
