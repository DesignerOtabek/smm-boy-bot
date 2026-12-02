from __future__ import annotations

from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from handlers.states import ManualReceiptFlow, TopUpFlow
from keyboards.admin_kb import admin_payment_verify_kb
from keyboards.inline import (
    back_to_menu_kb,
    balance_menu_kb,
    cancel_fsm_kb,
    manual_receipt_kb,
)
from services.admin_service import get_setting_value
from services.notification_service import NotificationService
from services.payment_service import (
    create_payment_intent,
    get_payment_by_id,
    submit_manual_payment_receipt,
)
from services.user_service import list_user_transactions
from utils.formatting import ce, esc, fmt_datetime, fmt_money, pro_card, section_banner
from utils.telegram import send_humo_payment_card
from utils.validators import parse_positive_decimal

router = Router(name="balance")


@router.callback_query(F.data == "menu:balance")
async def cb_balance(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    min_raw = await get_setting_value(session, "min_topup_uzs", str(settings.min_topup_uzs))
    card = pro_card(
        f"{ce('money', '◈')} <b>Joriy balans:</b>  <code>{fmt_money(db_user.balance)}</code>",
        f"{ce('bolt', '◈')} <b>Asosiy tizim:</b>  HUMO Karta",
        f"{ce('ok', '◈')} <b>Minimal to'ldirish:</b>  <code>{fmt_money(min_raw)}</code>",
    )
    text = (
        f"{section_banner('MENING BALANSIM', 'Tezkor va ishonchli moliyaviy boshqaruv', icon='money')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '▸')} <i>Hisobingizni 24/7 bir necha soniyada to'ldiring:</i>"
    )
    await edit_or_answer(callback, text, balance_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "bal:history")
async def cb_balance_history(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    txs = await list_user_transactions(session, db_user.id, limit=12)
    if not txs:
        lines = ["ℹ️ Hozircha moliyaviy tranzaksiyalar mavjud emas."]
    else:
        lines = []
        for tx in txs:
            sign = "+" if tx.amount >= 0 else ""
            lines.append(
                f"• <b>{sign}{fmt_money(tx.amount)}</b> | {esc(tx.description)}\n"
                f"  <i>{fmt_datetime(tx.created_at)} | Qoldiq: {fmt_money(tx.balance_after)}</i>"
            )
    text = f"{section_banner('TRANZAKSIYALAR TARIXI')}\n\n" + "\n".join(lines)
    await edit_or_answer(callback, text, balance_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "bal:topup")
async def cb_topup_start(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    settings: Settings,
) -> None:
    min_raw = await get_setting_value(session, "min_topup_uzs", str(settings.min_topup_uzs))
    await state.clear()
    await state.set_state(TopUpFlow.waiting_custom_amount)
    card = pro_card(
        "◈ <b>To'lov usuli:</b>  HUMO | Asosiy Karta",
        f"◈ <b>Minimal summa:</b>  <code>{fmt_money(min_raw)}</code>",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('BALANS TO`LDIRISH', 'Tezkor to`lov oqimi')}\n\n"
        f"{card}\n\n"
        "▸ <i>Summani kiriting (masalan: <code>5000</code>):</i>",
        cancel_fsm_kb("menu:balance"),
    )
    await callback.answer()


@router.message(TopUpFlow.waiting_custom_amount)
async def msg_topup_custom(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    min_raw = await get_setting_value(session, "min_topup_uzs", str(settings.min_topup_uzs))
    min_val = Decimal(min_raw)
    ok, amount, err = parse_positive_decimal(message.text or "", min_val=min_val, max_val=Decimal("50000000"))
    if not ok or amount is None:
        await message.answer(err, parse_mode="HTML", reply_markup=cancel_fsm_kb("menu:balance"))
        return

    ok_pay, payment, init_res, msg = await create_payment_intent(
        session=session,
        settings=settings,
        user=db_user,
        amount_uzs=amount,
        method="manual",
        purpose="balance_topup",
    )
    if not ok_pay or not payment or not init_res:
        await message.answer(msg, parse_mode="HTML", reply_markup=back_to_menu_kb())
        await state.clear()
        return

    await session.commit()
    await state.clear()

    sup = await get_setting_value(session, "support_username", settings.support_username)
    await send_humo_payment_card(
        bot=bot,
        chat_id=message.from_user.id,
        caption=init_res.instructions,
        reply_markup=manual_receipt_kb(payment.id, sup),
    )


@router.callback_query(F.data.startswith("manual_send:"))
async def cb_manual_send_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    payment_id = int(callback.data.split(":", 1)[1])
    await state.set_state(ManualReceiptFlow.waiting_receipt)
    await state.update_data(payment_id=payment_id)
    await edit_or_answer(
        callback,
        "📸 To'lov chekining rasmini (skrinshot) yoki tranzaksiya ma'lumotini shu yerga yuboring:",
        cancel_fsm_kb(),
    )
    await callback.answer()


@router.message(ManualReceiptFlow.waiting_receipt)
async def msg_manual_receipt_received(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    data = await state.get_data()
    payment = await get_payment_by_id(session, int(data["payment_id"]))
    if not payment or payment.user_id != db_user.id:
        await state.clear()
        await message.answer("❌ To'lov topilmadi.", reply_markup=back_to_menu_kb())
        return

    photo_id = message.photo[-1].file_id if message.photo else None
    note_text = message.caption or message.text or ""
    if not photo_id and len(note_text.strip()) < 3:
        await message.answer("❌ Iltimos, chek rasmini yoki to'lov ma'lumotini yuboring.", reply_markup=cancel_fsm_kb())
        return

    ok, msg = await submit_manual_payment_receipt(
        session=session,
        payment=payment,
        receipt_file_id=photo_id,
        note=note_text,
    )
    await session.commit()
    await state.clear()

    if ok:
        notifier = NotificationService(bot, settings)
        uname = f"@{esc(db_user.username)}" if db_user.username else f"ID: {db_user.telegram_id}"
        admin_caption = (
            "🧾 <b>YANGI HUMO TO'LOV CHEKI</b>\n\n"
            f"👤 Mijoz: {uname} (<code>{db_user.telegram_id}</code>)\n"
            f"💳 To'lov kodi: <code>{esc(payment.payment_code)}</code>\n"
            f"💰 Summa: <b>{fmt_money(payment.amount)}</b>\n"
            f"📌 Maqsad: <b>{esc(payment.purpose)}</b>\n"
            f"📝 Izoh: <i>{esc(note_text or 'Rasm')}</i>"
        )
        await notifier.notify_admins(
            session,
            admin_caption,
            reply_markup=admin_payment_verify_kb(payment.id),
            photo_file_id=photo_id,
        )

    await message.answer(msg, parse_mode="HTML", reply_markup=back_to_menu_kb())
