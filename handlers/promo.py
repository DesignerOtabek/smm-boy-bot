from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from handlers.states import PromoFlow
from keyboards.inline import back_to_menu_kb, promo_input_kb, promo_menu_kb
from services.admin_service import get_setting_value
from services.notification_service import NotificationService
from services.promo_service import redeem_balance_promo
from utils.formatting import ce, fmt_money, pro_card, section_banner
from utils.validators import validate_promo_code

router = Router(name="promo")


@router.callback_query(F.data == "menu:promo")
async def cb_promo_menu(callback: CallbackQuery, session: AsyncSession) -> None:
    channel_url = await get_setting_value(session, "promo_channel_url", "https://t.me/smm_boy")
    card = pro_card(
        f"{ce('ticket', '🎟')} Maxsus promo-kodlar orqali balansingizga bepul mablag' qo'shing",
        f"{ce('gift', '🎁')} yoki buyurtmalarda chegirmalarga ega bo'ling!",
    )
    text = (
        f"{section_banner('PROMO-KODLAR', 'Chegirma va bonuslar markazi', icon='ticket')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '▸')} <i>Promo-kodni faollashtiring yoki kanalimizdan oling:</i>"
    )
    await edit_or_answer(callback, text, promo_menu_kb(channel_url))
    await callback.answer()


@router.callback_query(F.data == "promo:enter")
async def cb_promo_enter(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    channel_url = await get_setting_value(session, "promo_channel_url", "https://t.me/smm_boy")
    await state.set_state(PromoFlow.waiting_code)
    card = pro_card(
        f"{ce('edit', '✍️')} <b>Promo-kodingizni shu yerga yozib yuboring</b>",
        f"{ce('gift', '🎁')} Hali kodingiz yo'qmi? Pastdagi tugma orqali kanalimizdan oling!",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('PROMO-KOD KIRITISH', icon='ticket')}\n\n{card}",
        promo_input_kb(channel_url),
    )
    await callback.answer()


@router.message(PromoFlow.waiting_code)
async def msg_promo_redeem(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    channel_url = await get_setting_value(session, "promo_channel_url", "https://t.me/smm_boy")
    ok_fmt, code, err = validate_promo_code(message.text or "")
    if not ok_fmt:
        await message.answer(err, parse_mode="HTML", reply_markup=promo_input_kb(channel_url))
        return

    ok, bonus, msg = await redeem_balance_promo(session, db_user, code)
    await session.commit()
    await state.clear()

    if ok:
        notifier = NotificationService(bot, settings)
        await notifier.notify_promo_activated(db_user, code, fmt_money(bonus))

    await message.answer(msg, parse_mode="HTML", reply_markup=back_to_menu_kb())
