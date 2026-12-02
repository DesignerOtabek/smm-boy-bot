from __future__ import annotations

from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import User
from handlers.common import edit_or_answer
from keyboards.inline import (
    back_to_menu_kb,
    order_detail_kb,
    order_payment_methods_kb,
    orders_list_kb,
)
from services.notification_service import NotificationService
from services.order_service import (
    cancel_order_by_user,
    get_order_by_id,
    list_user_orders,
    sync_order_with_provider,
)
from utils.formatting import ce, esc, fmt_datetime, fmt_money, order_status_badge, pro_card, section_banner

router = Router(name="orders")
PAGE_SIZE = 6


@router.callback_query(F.data.startswith("menu:orders:"))
async def cb_orders_list(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    page = int(callback.data.split(":")[2])
    orders = await list_user_orders(session, db_user.id, limit=PAGE_SIZE + 1, offset=page * PAGE_SIZE)
    has_next = len(orders) > PAGE_SIZE
    items = orders[:PAGE_SIZE]

    if not items and page == 0:
        await edit_or_answer(
            callback,
            f"{section_banner('MENING BUYURTMALARIM')}\n\nℹ️ Sizda hali buyurtmalar mavjud emas.",
            back_to_menu_kb(),
        )
        await callback.answer()
        return

    text = (
        f"{section_banner('MENING BUYURTMALARIM', icon='rocket')}\n\n"
        f"{ce('note', '📦')} Sahifa: <b>{page + 1}</b>\n"
        f"{ce('bolt', '▸')} <i>Tafsilotlarni ko'rish uchun buyurtmani tanlang:</i>"
    )
    await edit_or_answer(callback, text, orders_list_kb(items, page=page, has_next=has_next))
    await callback.answer()


@router.callback_query(F.data.startswith("ord_view:"))
async def cb_order_view(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    order_id = int(callback.data.split(":", 1)[1])
    order = await get_order_by_id(session, order_id)
    if not order or order.user_id != db_user.id:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return

    pname = order.product.name if order.product else f"Mahsulot #{order.product_id}"
    ext_line = f"\n🔌 Tashqi ID: <code>{esc(order.external_order_id)}</code>" if order.external_order_id else ""
    note_line = f"\n💬 Izoh: <i>{esc(order.admin_note)}</i>" if order.admin_note else ""

    card = pro_card(
        f"{ce('rocket', '◈')} <b>Buyurtma ID:</b>  <code>{esc(order.order_code)}</code>",
        f"{ce('star', '◈')} <b>Xizmat:</b>  {esc(pname)}",
        f"{ce('user', '◈')} <b>Manzil:</b>  <code>{esc(order.target_input)}</code>",
        f"{ce('money', '◈')} <b>Miqdor:</b>  <code>{order.quantity:,}</code>  •  <code>{fmt_money(order.total_amount)}</code>",
        f"{ce('ok', '◈')} <b>Holat:</b>  {order_status_badge(order.status)}",
        f"{ce('bolt', '◈')} <b>Sana:</b>  <i>{fmt_datetime(order.created_at)}</i>",
    )
    text = (
        f"{section_banner('BUYURTMA TAFSILOTI', icon='rocket')}\n\n"
        f"{card}{ext_line}{note_line}"
    )
    await edit_or_answer(callback, text, order_detail_kb(order))
    await callback.answer()


@router.callback_query(F.data.startswith("ord_paymenu:"))
async def cb_order_paymenu(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    order_id = int(callback.data.split(":", 1)[1])
    order = await get_order_by_id(session, order_id)
    if not order or order.user_id != db_user.id:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return
    if order.status != "Pending":
        await callback.answer(f"ℹ️ Buyurtma holati: {order.status}", show_alert=True)
        return

    can_bal = Decimal(db_user.balance) >= Decimal(order.total_amount)
    text = (
        f"{section_banner('TO`LOV USULI')}\n\n"
        f"📦 Buyurtma ID: <code>{esc(order.order_code)}</code>\n"
        f"💰 To'lov summasi: <b>{fmt_money(order.total_amount)}</b>\n"
        f"💳 Balansingiz: <b>{fmt_money(db_user.balance)}</b>"
    )
    await edit_or_answer(
        callback,
        text,
        order_payment_methods_kb(
            order.id,
            can_bal,
            click_enabled=settings.is_click_configured,
            payme_enabled=settings.is_payme_configured,
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("ord_sync:"))
async def cb_order_sync(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    order_id = int(callback.data.split(":", 1)[1])
    order = await get_order_by_id(session, order_id)
    if not order or order.user_id != db_user.id:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return

    notifier = NotificationService(bot, settings)
    ok, msg = await sync_order_with_provider(session, order, notifier=notifier)
    await session.commit()
    await callback.answer(msg[:190], show_alert=not ok)
    await cb_order_view(callback, session, db_user)


@router.callback_query(F.data.startswith("ord_cancel:"))
async def cb_order_cancel(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    order_id = int(callback.data.split(":", 1)[1])
    order = await get_order_by_id(session, order_id)
    if not order or order.user_id != db_user.id:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return

    notifier = NotificationService(bot, settings)
    ok, msg = await cancel_order_by_user(session, db_user, order, notifier=notifier)
    await session.commit()
    await callback.answer(msg[:190], show_alert=True)
    await cb_order_view(callback, session, db_user)
