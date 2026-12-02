from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from keyboards.inline import force_sub_kb, main_menu_kb
from services.admin_service import is_user_admin
from services.referral_service import register_referral
from services.subscription_service import get_unsubscribed_channels
from utils.formatting import ce, esc, fmt_money, pro_card, section_banner

router = Router(name="start")


def _main_menu_text(user: User) -> str:
    uname = f"@{esc(user.username)}" if user.username else f"ID: {user.telegram_id}"
    card = pro_card(
        f"{ce('user', '👤')} <b>Foydalanuvchi:</b>  {esc(user.full_name)} (<code>{uname}</code>)",
        f"{ce('money', '💰')} <b>Balans:</b>  <code>{fmt_money(user.balance)}</code>",
        f"{ce('rocket', '🚀')} <b>Buyurtmalar:</b>  <code>{user.total_orders} ta</code>  •  {ce('ok', '✅')} <b>Faol</b>",
    )
    return (
        f"{section_banner('MARKETPLACE', 'Tezkor • Kafolatli • 24/7 Avtomatik Tizim', icon='diamond')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '⚡')} <b>Kerakli xizmat bo'limini tanlang:</b>"
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    await state.clear()

    # Check referral deep-link: /start ref_CODE or /start CODE
    args = (message.text or "").split(maxsplit=1)
    if len(args) > 1:
        raw_param = args[1].strip()
        ref_code = raw_param[4:] if raw_param.lower().startswith("ref_") else raw_param
        if ref_code:
            ok, _ = await register_referral(session, db_user, ref_code)
            if ok:
                await session.commit()

    is_admin = await is_user_admin(session, settings, db_user.telegram_id)
    await edit_or_answer(
        message,
        _main_menu_text(db_user),
        main_menu_kb(is_admin=is_admin),
    )


@router.message(Command("menu"))
async def cmd_menu(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    await state.clear()
    is_admin = await is_user_admin(session, settings, db_user.telegram_id)
    await edit_or_answer(
        message,
        _main_menu_text(db_user),
        main_menu_kb(is_admin=is_admin),
    )


@router.message(Command("myid"))
async def cmd_myid(message: Message, db_user: User) -> None:
    await message.answer(
        f"🆔 Sizning Telegram ID: <code>{db_user.telegram_id}</code>",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "sub:check")
async def cb_check_subscription(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    is_admin = await is_user_admin(session, settings, db_user.telegram_id)
    missing = await get_unsubscribed_channels(bot, session, db_user.telegram_id)
    if missing:
        from services.subscription_service import list_required_channels

        all_active = await list_required_channels(session, active_only=True)
        await callback.answer("❌ Hali barcha kanallarga obuna bo'lmadingiz!", show_alert=True)
        card = pro_card(
            "🔒 <b>Obuna tasdiqlanmadi</b>",
            "Iltimos, barcha ko'rsatilgan kanal va guruhlarga a'zo bo'ling:",
        )
        await edit_or_answer(
            callback,
            f"{section_banner('MAJBURIY OBUNA')}\n\n{card}",
            force_sub_kb(all_active or missing),
        )
        return

    await state.clear()
    await edit_or_answer(callback, _main_menu_text(db_user), main_menu_kb(is_admin=is_admin))
    await callback.answer("✅ Obuna tasdiqlandi! Xush kelibsiz!")


@router.callback_query(F.data == "menu:home")
async def cb_menu_home(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    await state.clear()
    is_admin = await is_user_admin(session, settings, db_user.telegram_id)
    await edit_or_answer(callback, _main_menu_text(db_user), main_menu_kb(is_admin=is_admin))
    await callback.answer()


@router.callback_query(F.data.startswith("fsm_cancel:"))
async def cb_fsm_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    await state.clear()
    is_admin = await is_user_admin(session, settings, db_user.telegram_id)
    await edit_or_answer(callback, _main_menu_text(db_user), main_menu_kb(is_admin=is_admin))
    await callback.answer("❌ Amal bekor qilindi.")
