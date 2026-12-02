from __future__ import annotations

import asyncio
from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from admin.filters import AdminFilter
from admin.states import AdminStates
from config import Settings
from utils.telegram import edit_or_answer
from keyboards.admin_kb import (
    admin_admins_kb,
    admin_back_kb,
    admin_categories_kb,
    admin_home_kb,
    admin_manual_payments_kb,
    admin_order_actions_kb,
    admin_orders_filter_kb,
    admin_payment_verify_kb,
    admin_price_categories_kb,
    admin_price_products_kb,
    admin_prices_hub_kb,
    admin_product_actions_kb,
    admin_product_categories_kb,
    admin_products_kb,
    admin_promos_kb,
    admin_provider_actions_kb,
    admin_providers_kb,
    admin_settings_kb,
    admin_subs_kb,
    admin_user_actions_kb,
    admin_users_kb,
)
from services.admin_service import (
    add_admin_user,
    bulk_adjust_prices_percent,
    check_provider_health,
    find_user,
    get_all_active_user_ids,
    get_dashboard_stats,
    get_provider,
    get_setting_value,
    list_admins,
    list_orders_for_admin,
    list_providers,
    list_recent_users,
    remove_admin_user,
    set_setting_value,
    update_provider_credentials,
)
from services.catalog_service import (
    create_category,
    create_product,
    get_product,
    import_smm_services_to_catalog,
    list_all_categories,
    list_categories_by_section,
    list_products_by_category,
    toggle_category_active,
    toggle_product_active,
    update_product_price,
)
from services.notification_service import NotificationService
from services.order_service import admin_update_order_status, get_order_by_code, get_order_by_id
from services.payment_service import (
    confirm_verified_payment,
    get_payment_by_id,
    list_pending_manual_payments,
    reject_manual_payment,
)
from services.promo_service import create_promo_code, list_promo_codes, toggle_promo_code
from services.referral_service import get_admin_referral_overview
from services.subscription_service import (
    add_required_channel,
    check_bot_admin_in_channel,
    delete_required_channel,
    list_required_channels,
    toggle_required_channel,
)
from services.user_service import adjust_user_balance, get_user_by_id
from utils.formatting import ce, esc, fmt_datetime, fmt_money, order_status_badge, pro_card, section_banner
from utils.security import mask_secret
from utils.validators import parse_positive_decimal, validate_promo_code

router = Router(name="admin")
router.message.filter(AdminFilter())
router.callback_query.filter(AdminFilter())


def _admin_home_text() -> str:
    card = pro_card(
        f"{ce('bot', '◈')} <b>Tizim:</b>  SMM BOY Boshqaruv Markazi",
        f"{ce('bolt', '◈')} <b>Imkoniyatlar:</b>  Narxlar • Buyurtmalar • Cheklar • Obuna",
    )
    return (
        f"{section_banner('ADMIN PANEL', 'Boshqaruv va monitoring markazi', icon='crown')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '▸')} <i>Kerakli boshqaruv bo'limini tanlang:</i>"
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await edit_or_answer(
        message,
        _admin_home_text(),
        admin_home_kb(),
    )


@router.callback_query(F.data == "admin:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await edit_or_answer(callback, _admin_home_text(), admin_home_kb())
    await callback.answer()


# ── Dashboard ───────────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:dashboard")
async def cb_admin_dashboard(callback: CallbackQuery, session: AsyncSession) -> None:
    stats = await get_dashboard_stats(session)
    users_card = pro_card(
        f"{ce('people', '◈')} <b>Jami mijozlar:</b>  <b>{stats['total_users']}</b>  (Bugun: +{stats['today_users']})",
        f"{ce('bolt', '◈')} <b>24 soatda faol:</b>  <b>{stats['active_users_24h']}</b>",
        f"{ce('money', '◈')} <b>Mijozlar hamyonida:</b>  <code>{fmt_money(stats['total_user_balances'])}</code>",
    )
    orders_card = pro_card(
        f"{ce('rocket', '◈')} <b>Jami buyurtmalar:</b>  <b>{stats['total_orders']}</b>  (Bugun: {stats['today_orders']})",
        f"{ce('hourglass', '◈')} <b>Jarayonda:</b>  <b>{stats['pending_orders']}</b>  •  {ce('ok', '✅')} Bajarilgan: <b>{stats['completed_orders']}</b>",
        f"💰 <b>Bugungi tushum:</b>  <code>{fmt_money(stats['today_revenue'])}</code>",
        f"💎 <b>Umumiy tushum:</b>  <code>{fmt_money(stats['total_revenue'])}</code>",
        f"🧾 <b>Tekshiruvdagi cheklar:</b>  <b>{stats['pending_manual_payments']}</b>",
    )
    text = (
        f"{section_banner('DASHBOARD', 'Jonli statistika va moliyaviy ko`rsatkichlar', icon='stats')}\n\n"
        f"{users_card}\n\n"
        f"{orders_card}"
    )
    await edit_or_answer(callback, text, admin_back_kb())
    await callback.answer()


# ── Manage Users ────────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:users")
async def cb_admin_users(callback: CallbackQuery, session: AsyncSession) -> None:
    users = await list_recent_users(session, limit=10)
    lines = [
        f"• <code>{u.telegram_id}</code> | @{esc(u.username or '—')} | <b>{fmt_money(u.balance)}</b>"
        f"{' 🚫' if u.is_blocked else ''}"
        for u in users
    ]
    text = (
        f"{section_banner('FOYDALANUVCHILAR')}\n\n"
        "📋 Oxirgi ro'yxatdan o'tganlar:\n" + ("\n".join(lines) if lines else "Bo'sh")
    )
    await edit_or_answer(callback, text, admin_users_kb())
    await callback.answer()


@router.callback_query(F.data == "admin:user_search")
async def cb_admin_user_search(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.search_user)
    await edit_or_answer(
        callback,
        "🔍 Foydalanuvchining <b>Telegram ID</b> sini yoki <b>@username</b> ini yuboring:",
        admin_back_kb("admin:users"),
    )
    await callback.answer()


@router.message(AdminStates.search_user)
async def msg_admin_user_search(message: Message, state: FSMContext, session: AsyncSession) -> None:
    user = await find_user(session, message.text or "")
    await state.clear()
    if not user:
        await message.answer("❌ Foydalanuvchi topilmadi.", reply_markup=admin_users_kb())
        return
    text = (
        f"{section_banner('FOYDALANUVCHI MA`LUMOTI')}\n\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Username: @{esc(user.username or '—')}\n"
        f"💳 Balans: <b>{fmt_money(user.balance)}</b>\n"
        f"📦 Buyurtmalar: <b>{user.total_orders}</b> (✅ {user.completed_orders})\n"
        f"🚫 Bloklangan: <b>{'Ha' if user.is_blocked else 'Yo`q'}</b>\n"
        f"📅 Sana: <i>{fmt_datetime(user.created_at)}</i>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=admin_user_actions_kb(user.id, user.is_blocked))


@router.callback_query(F.data.startswith("admin:ubal_"))
async def cb_admin_user_balance_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    action, uid_str = callback.data.split(":")[1].split("_", 1)[1], callback.data.split(":")[2]
    await state.set_state(AdminStates.adjust_balance)
    await state.update_data(target_user_id=int(uid_str), mode=action)
    verb = "qo'shish" if action == "add" else "yechish"
    await edit_or_answer(
        callback,
        f"💰 Foydalanuvchi balansiga {verb} uchun summani kiriting (so'm):",
        admin_back_kb("admin:users"),
    )
    await callback.answer()


@router.message(AdminStates.adjust_balance)
async def msg_admin_user_balance(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    ok, amount, err = parse_positive_decimal(message.text or "", min_val=Decimal("100"))
    if not ok or amount is None:
        await message.answer(err, parse_mode="HTML", reply_markup=admin_back_kb("admin:users"))
        return

    data = await state.get_data()
    user = await get_user_by_id(session, int(data["target_user_id"]))
    await state.clear()
    if not user:
        await message.answer("❌ Foydalanuvchi topilmadi.", reply_markup=admin_users_kb())
        return

    delta = amount if data["mode"] == "add" else -amount
    try:
        await adjust_user_balance(
            session=session,
            user=user,
            delta=delta,
            tx_type="admin_adjust",
            description=f"Admin balans o'zgartirish ({message.from_user.id})",
        )
        await session.commit()
    except ValueError as exc:
        await message.answer(f"❌ {exc}", reply_markup=admin_user_actions_kb(user.id, user.is_blocked))
        return

    notifier = NotificationService(bot, settings)
    sign = "+" if delta > 0 else ""
    await notifier.send_to_user(
        user.telegram_id,
        f"💳 <b>BALANS YANGILANDI</b>\n\nAdmin tomonidan balansingizga: <b>{sign}{fmt_money(delta)}</b>\n"
        f"Joriy balans: <b>{fmt_money(user.balance)}</b>",
    )
    await message.answer(
        f"✅ Balans yangilandi. Yangi balans: <b>{fmt_money(user.balance)}</b>",
        parse_mode="HTML",
        reply_markup=admin_user_actions_kb(user.id, user.is_blocked),
    )


@router.callback_query(F.data.startswith("admin:utoggle_block:"))
async def cb_admin_toggle_block(callback: CallbackQuery, session: AsyncSession) -> None:
    uid = int(callback.data.split(":")[2])
    user = await get_user_by_id(session, uid)
    if not user:
        await callback.answer("❌ Topilmadi.", show_alert=True)
        return
    user.is_blocked = not user.is_blocked
    await session.commit()
    await callback.answer("🚫 Bloklandi" if user.is_blocked else "🔓 Blokdan chiqarildi", show_alert=True)
    await edit_or_answer(
        callback,
        f"👤 @{esc(user.username or str(user.telegram_id))}\n"
        f"Holat: <b>{'Bloklangan' if user.is_blocked else 'Faol'}</b>",
        admin_user_actions_kb(user.id, user.is_blocked),
    )


# ── Orders Management ───────────────────────────────────────────────────────
@router.callback_query(F.data.startswith("admin:orders:"))
async def cb_admin_orders(callback: CallbackQuery, session: AsyncSession) -> None:
    flt = callback.data.split(":")[2]
    status_filter = None if flt == "all" else flt
    orders = await list_orders_for_admin(session, status_filter=status_filter, limit=12)
    await edit_or_answer(
        callback,
        f"{section_banner('BUYURTMALARNI BOSHQARISH')}\n\nFiltr: <b>{esc(flt)}</b>",
        admin_orders_filter_kb(orders),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:ord_search")
async def cb_admin_ord_search(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.search_order)
    await edit_or_answer(
        callback,
        "🔍 Qidirish uchun buyurtma kodini yuboring (masalan: <code>SMM-A1B2C3</code>):",
        admin_back_kb("admin:orders:all"),
    )
    await callback.answer()


@router.message(AdminStates.search_order)
async def msg_admin_ord_search(message: Message, state: FSMContext, session: AsyncSession) -> None:
    order = await get_order_by_code(session, message.text or "")
    await state.clear()
    if not order:
        await message.answer("❌ Bunday buyurtma topilmadi.", reply_markup=admin_back_kb("admin:orders:all"))
        return
    uname = f"@{esc(order.user.username)}" if order.user and order.user.username else str(order.user_id)
    pname = order.product.name if order.product else str(order.product_id)
    card = pro_card(
        f"◈ <b>ID:</b>  <code>{esc(order.order_code)}</code>",
        f"◈ <b>Mijoz:</b>  {uname}",
        f"◈ <b>Xizmat:</b>  {esc(pname)}",
        f"◈ <b>Manzil:</b>  <code>{esc(order.target_input)}</code>",
        f"◈ <b>Miqdor:</b>  <code>{order.quantity:,}</code>  •  <code>{fmt_money(order.total_amount)}</code>",
        f"◈ <b>Holat:</b>  {order_status_badge(order.status)}",
    )
    await message.answer(
        f"{section_banner('ADMIN BUYURTMA')}\n\n{card}",
        parse_mode="HTML",
        reply_markup=admin_order_actions_kb(order),
    )


@router.callback_query(F.data.startswith("admin:ord:"))
async def cb_admin_order_view(callback: CallbackQuery, session: AsyncSession) -> None:
    oid = int(callback.data.split(":")[2])
    order = await get_order_by_id(session, oid)
    if not order:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return
    uname = f"@{esc(order.user.username)}" if order.user and order.user.username else str(order.user_id)
    pname = order.product.name if order.product else str(order.product_id)
    text = (
        f"{section_banner('ADMIN BUYURTMA')}\n\n"
        f"📦 ID: <code>{esc(order.order_code)}</code>\n"
        f"👤 Mijoz: {uname}\n"
        f"🛍 Xizmat: <b>{esc(pname)}</b>\n"
        f"🎯 Manzil: <code>{esc(order.target_input)}</code>\n"
        f"🔢 Miqdor: <b>{order.quantity:,}</b>\n"
        f"💰 Summa: <b>{fmt_money(order.total_amount)}</b>\n"
        f"📌 Holat: {order_status_badge(order.status)}"
    )
    await edit_or_answer(callback, text, admin_order_actions_kb(order))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:ord_set:"))
async def cb_admin_order_set_status(
    callback: CallbackQuery,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    _, _, oid_str, new_status = callback.data.split(":", 3)
    order = await get_order_by_id(session, int(oid_str))
    if not order:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return
    notifier = NotificationService(bot, settings)
    ok, msg = await admin_update_order_status(session, order, new_status, notifier=notifier)
    await session.commit()
    await callback.answer(msg[:190], show_alert=True)
    await cb_admin_order_view(callback, session)


# ── Manual Payment Verification ─────────────────────────────────────────────
@router.callback_query(F.data == "admin:payments")
async def cb_admin_payments(callback: CallbackQuery, session: AsyncSession) -> None:
    pending = await list_pending_manual_payments(session)
    text = (
        f"{section_banner('TO`LOVLARNI TASDIQLASH')}\n\n"
        f"🧾 Tekshiruv kutayotgan to'lovlar soni: <b>{len(pending)}</b>"
    )
    await edit_or_answer(callback, text, admin_manual_payments_kb(pending))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:pay_view:"))
async def cb_admin_pay_view(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    pid = int(callback.data.split(":")[2])
    pay = await get_payment_by_id(session, pid)
    if not pay:
        await callback.answer("❌ To'lov topilmadi.", show_alert=True)
        return
    uname = f"@{esc(pay.user.username)}" if pay.user and pay.user.username else str(pay.user_id)
    caption = (
        f"{section_banner('TO`LOV CHEKI')}\n\n"
        f"💳 Kod: <code>{esc(pay.payment_code)}</code>\n"
        f"👤 Mijoz: {uname}\n"
        f"💰 Summa: <b>{fmt_money(pay.amount)}</b>\n"
        f"📌 Maqsad: <b>{esc(pay.purpose)}</b>\n"
        f"📝 Izoh: <i>{esc(pay.verification_note or '—')}</i>"
    )
    if pay.receipt_file_id:
        await bot.send_photo(
            chat_id=callback.from_user.id,
            photo=pay.receipt_file_id,
            caption=caption,
            parse_mode="HTML",
            reply_markup=admin_payment_verify_kb(pay.id),
        )
        await callback.answer()
    else:
        await edit_or_answer(callback, caption, admin_payment_verify_kb(pay.id))
        await callback.answer()


@router.callback_query(F.data.startswith("admin:pay_ok:"))
async def cb_admin_pay_ok(
    callback: CallbackQuery,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    pid = int(callback.data.split(":")[2])
    pay = await get_payment_by_id(session, pid)
    if not pay:
        await callback.answer("❌ To'lov topilmadi.", show_alert=True)
        return
    notifier = NotificationService(bot, settings)
    ok, msg = await confirm_verified_payment(
        session=session,
        settings=settings,
        payment=pay,
        verified_by_admin_id=callback.from_user.id,
        notifier=notifier,
    )
    await session.commit()
    await callback.answer(msg[:190], show_alert=True)


@router.callback_query(F.data.startswith("admin:pay_no:"))
async def cb_admin_pay_no(
    callback: CallbackQuery,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    pid = int(callback.data.split(":")[2])
    pay = await get_payment_by_id(session, pid)
    if not pay:
        await callback.answer("❌ To'lov topilmadi.", show_alert=True)
        return
    notifier = NotificationService(bot, settings)
    ok, msg = await reject_manual_payment(
        session=session,
        payment=pay,
        admin_telegram_id=callback.from_user.id,
        notifier=notifier,
    )
    await session.commit()
    await callback.answer(msg[:190], show_alert=True)


# ── Categories & Products ───────────────────────────────────────────────────
@router.callback_query(F.data == "admin:cats")
async def cb_admin_cats(callback: CallbackQuery, session: AsyncSession) -> None:
    cats = await list_all_categories(session, active_only=False)
    await edit_or_answer(
        callback,
        f"{section_banner('KATEGORIYALAR')}\n\nHolatni o'zgartirish uchun kategoriyani bosing:",
        admin_categories_kb(cats),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:cat_toggle:"))
async def cb_admin_cat_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])
    await toggle_category_active(session, cid)
    await session.commit()
    await cb_admin_cats(callback, session)


@router.callback_query(F.data == "admin:cat_add")
async def cb_admin_cat_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_category)
    await edit_or_answer(
        callback,
        "➕ Yangi kategoriya qo'shish formati:\n"
        "<code>section_type | icon | nomi | tavsif</code>\n\n"
        "Section turlari: <code>smm_tg, smm_ig, smm_tt, smm_uz, nft, stars, premium, gifts</code>\n"
        "Misol: <code>smm_tt | 🎵 | TikTok SMM | TikTok xizmatlari</code>",
        admin_back_kb("admin:cats"),
    )
    await callback.answer()


@router.message(AdminStates.add_category)
async def msg_admin_cat_add(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 3:
        await message.answer("❌ Format noto'g'ri. Kamida 3 ta qism (|) kiriting.")
        return
    section_type, icon, name = parts[0].lower(), parts[1], parts[2]
    desc = parts[3] if len(parts) > 3 else ""
    if section_type not in {"smm_tg", "smm_ig", "smm_tt", "smm_uz", "stars", "nft", "premium", "gifts", "usernames", "smm"}:
        await message.answer("❌ Noto'g'ri section_type.")
        return
    await create_category(session, section_type, name, icon, desc)
    await session.commit()
    await state.clear()
    cats = await list_all_categories(session)
    await message.answer("✅ Kategoriya qo'shildi!", reply_markup=admin_categories_kb(cats))


@router.callback_query(F.data == "admin:prods")
async def cb_admin_prods(callback: CallbackQuery, session: AsyncSession) -> None:
    cats = await list_all_categories(session, active_only=False)
    await edit_or_answer(
        callback,
        f"{section_banner('MAHSULOTLAR VA NARXLAR')}\n\n"
        "📂 Narx yoki xizmatni tahrirlash uchun kategoriyani tanlang:",
        admin_product_categories_kb(cats),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:prods_cat:"))
async def cb_admin_prods_by_cat(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])
    from sqlalchemy import select
    from database.models import Product
    prods = list(
        (await session.scalars(select(Product).where(Product.category_id == cid).order_by(Product.sort_order, Product.id))).all()
    )
    await edit_or_answer(
        callback,
        f"{section_banner('MAHSULOTLAR')}\n\nTahrirlash uchun mahsulotni tanlang (👨‍💻=Admin, ⚡=API):",
        admin_products_kb(prods, category_id=cid),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:prod_view:"))
async def cb_admin_prod_view(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    prod = await get_product(session, pid)
    if not prod:
        await callback.answer("❌ Topilmadi.", show_alert=True)
        return
    mode_desc = "👨‍💻 Admin (Qo'lda bajariladi)" if prod.delivery_type == "manual" else "⚡ API (Avtomatik)"
    text = (
        f"{section_banner('MAHSULOT BOSHQARUVI')}\n\n"
        f"💠 <b>{esc(prod.name)}</b>\n"
        f"💰 Narx: <b>{fmt_money(prod.price)}</b> / {prod.price_unit:,}\n"
        f"🔢 Miqdor: <b>{prod.min_quantity:,} – {prod.max_quantity:,}</b>\n"
        f"🚀 Yetkazish: <b>{mode_desc}</b>\n"
        f"📌 Holat: <b>{'🟢 Faol' if prod.is_active else '🔴 O`chirilgan'}</b>"
    )
    await edit_or_answer(callback, text, admin_product_actions_kb(prod))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:prod_toggle:"))
async def cb_admin_prod_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    await toggle_product_active(session, pid)
    await session.commit()
    await cb_admin_prod_view(callback, session)


@router.callback_query(F.data.startswith("admin:prod_mode:"))
async def cb_admin_prod_mode(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    prod = await get_product(session, pid)
    if not prod:
        await callback.answer("❌ Topilmadi.", show_alert=True)
        return
    prod.delivery_type = "api" if prod.delivery_type == "manual" else "manual"
    await session.commit()
    await callback.answer(f"🚀 Turi: {prod.delivery_type.upper()}", show_alert=True)
    await cb_admin_prod_view(callback, session)


@router.callback_query(F.data.startswith("admin:prod_name:"))
async def cb_admin_prod_name(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.edit_product_name)
    await state.update_data(prod_id=pid)
    await edit_or_answer(callback, "✏️ Mahsulot uchun yangi nomni kiriting:", admin_back_kb("admin:prods"))
    await callback.answer()


@router.message(AdminStates.edit_product_name)
async def msg_admin_prod_name(message: Message, state: FSMContext, session: AsyncSession) -> None:
    new_name = (message.text or "").strip()
    if len(new_name) < 2:
        await message.answer("❌ Nom juda qisqa.")
        return
    data = await state.get_data()
    prod = await get_product(session, int(data["prod_id"]))
    await state.clear()
    if prod:
        prod.name = new_name[:160]
        await session.commit()
        await message.answer(
            f"✅ Nomi yangilandi: <b>{esc(prod.name)}</b>",
            parse_mode="HTML",
            reply_markup=admin_product_actions_kb(prod),
        )


@router.callback_query(F.data.startswith("admin:prod_qty:"))
async def cb_admin_prod_qty(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.edit_product_qty)
    await state.update_data(prod_id=pid)
    await edit_or_answer(
        callback,
        "🔢 Yangi minimal va maksimal miqdorni kiriting (<code>MIN | MAX</code>):\n"
        "Misol: <code>50 | 10000</code>",
        admin_back_kb("admin:prods"),
    )
    await callback.answer()


@router.message(AdminStates.edit_product_qty)
async def msg_admin_prod_qty(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        await message.answer("❌ Format noto'g'ri. Namuna: <code>50 | 10000</code>", parse_mode="HTML")
        return
    min_q, max_q = max(1, int(parts[0])), max(1, int(parts[1]))
    if max_q < min_q:
        await message.answer("❌ Maksimal miqdor minimaldan kichik bo'lmasligi kerak.")
        return
    data = await state.get_data()
    prod = await get_product(session, int(data["prod_id"]))
    await state.clear()
    if prod:
        prod.min_quantity = min_q
        prod.max_quantity = max_q
        await session.commit()
        await message.answer(
            f"✅ Miqdor yangilandi: <b>{min_q:,} – {max_q:,}</b>",
            parse_mode="HTML",
            reply_markup=admin_product_actions_kb(prod),
        )


@router.callback_query(F.data.startswith("admin:prod_price:"))
async def cb_admin_prod_price(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.edit_product_price)
    await state.update_data(prod_id=pid)
    await edit_or_answer(callback, "💰 Yangi narxni kiriting (so'm):", admin_back_kb("admin:prods"))
    await callback.answer()


@router.message(AdminStates.edit_product_price)
async def msg_admin_prod_price(message: Message, state: FSMContext, session: AsyncSession) -> None:
    ok, price, err = parse_positive_decimal(message.text or "")
    if not ok or price is None:
        await message.answer(err, parse_mode="HTML")
        return
    data = await state.get_data()
    prod = await update_product_price(session, int(data["prod_id"]), price)
    await session.commit()
    await state.clear()
    if prod:
        await message.answer(
            f"✅ Narx yangilandi: <b>{fmt_money(prod.price)}</b>",
            parse_mode="HTML",
            reply_markup=admin_product_actions_kb(prod),
        )


@router.callback_query(F.data == "admin:prod_add")
async def cb_admin_prod_add(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    cats = await list_all_categories(session)
    cat_list = "\n".join(f"• ID <code>{c.id}</code> — {esc(c.name)}" for c in cats[:15])
    await state.set_state(AdminStates.add_product)
    await edit_or_answer(
        callback,
        "➕ Yangi mahsulot qo'shish formati:\n"
        "<code>category_id | nomi | narx | min_miqdor | max_miqdor | tavsif</code>\n\n"
        f"Kategoriyalar:\n{cat_list}",
        admin_back_kb("admin:prods"),
    )
    await callback.answer()


@router.message(AdminStates.add_product)
async def msg_admin_prod_add(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 3 or not parts[0].isdigit():
        await message.answer("❌ Format noto'g'ri. Namuna: <code>1 | VIP Star | 270 | 50 | 5000 | Tezkor</code>", parse_mode="HTML")
        return
    cid = int(parts[0])
    name = parts[1]
    ok, price, err = parse_positive_decimal(parts[2])
    if not ok or price is None:
        await message.answer(err, parse_mode="HTML")
        return
    min_q = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
    max_q = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 1000
    desc = parts[5] if len(parts) > 5 else ""
    await create_product(session, cid, name, price, desc, min_q, max_q)
    await session.commit()
    await state.clear()
    await message.answer("✅ Mahsulot qo'shildi!", reply_markup=admin_back_kb("admin:prods"))


# ── Promo Codes ─────────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:promos")
async def cb_admin_promos(callback: CallbackQuery, session: AsyncSession) -> None:
    promos = await list_promo_codes(session)
    await edit_or_answer(
        callback,
        f"{section_banner('PROMO-KODLAR BOSHQARUVI')}\n\nHolatni almashtirish uchun kodni bosing:",
        admin_promos_kb(promos),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:promo_toggle:"))
async def cb_admin_promo_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    await toggle_promo_code(session, pid)
    await session.commit()
    await cb_admin_promos(callback, session)


@router.callback_query(F.data == "admin:promo_add")
async def cb_admin_promo_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.create_promo)
    await edit_or_answer(
        callback,
        "🎟 Yangi promo-kod yaratish formati:\n"
        "<code>KOD | turi(percent/fixed/balance) | qiymat | limit</code>\n\n"
        "Misol: <code>SUPER20 | percent | 20 | 100</code>\n"
        "Yoki: <code>GIFT5000 | balance | 5000 | 50</code>",
        admin_back_kb("admin:promos"),
    )
    await callback.answer()


@router.message(AdminStates.create_promo)
async def msg_admin_promo_add(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 4:
        await message.answer("❌ Format noto'g'ri.")
        return
    ok_c, code, err = validate_promo_code(parts[0])
    if not ok_c:
        await message.answer(err, parse_mode="HTML")
        return
    dtype = parts[1].lower()
    if dtype not in {"percent", "fixed", "balance"}:
        await message.answer("❌ Turi faqat percent, fixed yoki balance bo'lishi kerak.")
        return
    ok_v, val, err_v = parse_positive_decimal(parts[2])
    if not ok_v or val is None:
        await message.answer(err_v, parse_mode="HTML")
        return
    limit = int(parts[3]) if parts[3].isdigit() else 100
    await create_promo_code(session, code, dtype, val, limit, created_by_admin_id=message.from_user.id)
    await session.commit()
    await state.clear()
    promos = await list_promo_codes(session)
    await message.answer(f"✅ Promo-kod <code>{code}</code> yaratildi!", parse_mode="HTML", reply_markup=admin_promos_kb(promos))


# ── Referral Stats ──────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:referrals")
async def cb_admin_referrals(callback: CallbackQuery, session: AsyncSession) -> None:
    ov = await get_admin_referral_overview(session)
    top_lines = [
        f"• @{esc(r['username'] or str(r['telegram_id']))} — {r['count']} ta ({fmt_money(r['earned'])})"
        for r in ov["top_referrers"]
    ]
    text = (
        f"{section_banner('REFERAL STATISTIKASI')}\n\n"
        f"👥 Jami takliflar: <b>{ov['total_refs']}</b>\n"
        f"✅ Mukofotlangan: <b>{ov['rewarded_refs']}</b>\n"
        f"🛡 Anti-fraud bloklangan: <b>{ov['fraud_refs']}</b>\n"
        f"💰 Jami to'langan bonus: <b>{fmt_money(ov['total_paid'])}</b>\n\n"
        f"🏆 <b>Top refererlar:</b>\n" + ("\n".join(top_lines) if top_lines else "Hozircha yo'q")
    )
    await edit_or_answer(callback, text, admin_back_kb())
    await callback.answer()


# ── API Providers ───────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:providers")
async def cb_admin_providers(callback: CallbackQuery, session: AsyncSession) -> None:
    providers = await list_providers(session)
    await edit_or_answer(
        callback,
        f"{section_banner('API PROVAYDERLAR')}\n\nSozlash yoki tekshirish uchun provayderni tanlang:",
        admin_providers_kb(providers),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:prov_view:"))
async def cb_admin_prov_view(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    prov = await get_provider(session, pid)
    if not prov:
        await callback.answer("❌ Topilmadi.", show_alert=True)
        return
    text = (
        f"{section_banner('PROVAYDER TAFSILOTI')}\n\n"
        f"🔌 Nomi: <b>{esc(prov.name)}</b>\n"
        f"🏷 Turi: <code>{esc(prov.provider_type)}</code>\n"
        f"🌐 API URL: <code>{esc(prov.api_url or 'Kiritilmagan')}</code>\n"
        f"🔑 API Key: <code>{esc(mask_secret(prov.api_key))}</code>\n"
        f"📌 Holat: <b>{'Faol' if prov.is_active else 'O`chirilgan'}</b> ({esc(prov.last_status)})"
    )
    await edit_or_answer(callback, text, admin_provider_actions_kb(prov.id, prov.provider_type))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:prov_import:"))
async def cb_admin_prov_import_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.import_smm_services)
    await state.update_data(provider_id=pid)
    await edit_or_answer(
        callback,
        "📥 <b>SMM XIZMATLARNI AVTO-IMPORT QILISH</b>\n\n"
        "USD kursi va ustama foizini kiriting (<code>USD_KURSI | USTAMA_%</code>):\n"
        "Misol: <code>12800 | 25</code>",
        admin_back_kb("admin:providers"),
    )
    await callback.answer()


@router.message(AdminStates.import_smm_services)
async def msg_admin_prov_import(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    try:
        usd_rate = Decimal(parts[0]) if parts and parts[0] else Decimal("12800")
        margin = Decimal(parts[1]) if len(parts) > 1 and parts[1] else Decimal("25")
    except Exception:
        await message.answer("❌ Noto'g'ri format. Namuna: <code>12800 | 25</code>", parse_mode="HTML")
        return

    data = await state.get_data()
    pid = int(data["provider_id"])
    ok, created_cnt, updated_cnt, msg = await import_smm_services_to_catalog(
        session=session,
        provider_id=pid,
        usd_to_uzs_rate=usd_rate,
        margin_percent=margin,
    )
    await session.commit()
    await state.clear()
    await message.answer(msg, parse_mode="HTML", reply_markup=admin_provider_actions_kb(pid, "smm"))


@router.callback_query(F.data.startswith("admin:prov_test:"))
async def cb_admin_prov_test(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    ok, msg = await check_provider_health(session, pid)
    await session.commit()
    await callback.answer(("🟢 " if ok else "🔴 ") + msg[:180], show_alert=True)
    await cb_admin_prov_view(callback, session)


@router.callback_query(F.data.startswith("admin:prov_edit:"))
async def cb_admin_prov_edit(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.edit_provider)
    await state.update_data(provider_id=pid)
    await edit_or_answer(
        callback,
        "🔑 Yangi API ma'lumotlarini quyidagi formatda yuboring:\n"
        "<code>API_URL | API_KEY</code>\n\n"
        "O'chirish uchun: <code>off</code> deb yuboring.",
        admin_back_kb("admin:providers"),
    )
    await callback.answer()


@router.message(AdminStates.edit_provider)
async def msg_admin_prov_edit(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    pid = int(data["provider_id"])
    raw = (message.text or "").strip()
    if raw.lower() == "off":
        prov = await update_provider_credentials(session, pid, "", "", is_active=False)
    else:
        parts = [p.strip() for p in raw.split("|", 1)]
        if len(parts) != 2 or not parts[0].startswith("http"):
            await message.answer("❌ Format: <code>https://panel.example.com/api/v2 | YOUR_KEY</code>", parse_mode="HTML")
            return
        prov = await update_provider_credentials(session, pid, parts[0], parts[1], is_active=True)

    await session.commit()
    await state.clear()
    if prov:
        await message.answer(
            f"✅ Provayder yangilandi ({prov.last_status}).",
            reply_markup=admin_provider_actions_kb(prov.id, prov.provider_type),
        )


# ── Broadcast ───────────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.broadcast_message)
    await edit_or_answer(
        callback,
        "📢 Barcha faol foydalanuvchilarga yuboriladigan xabarni (matn yoki rasm) yuboring:",
        admin_back_kb(),
    )
    await callback.answer()


@router.message(AdminStates.broadcast_message)
async def msg_admin_broadcast(message: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    user_ids = await get_all_active_user_ids(session)
    await state.clear()

    sent = 0
    failed = 0
    photo_id = message.photo[-1].file_id if message.photo else None
    text_body = message.caption or message.text or ""

    for uid in user_ids:
        try:
            if photo_id:
                await bot.send_photo(uid, photo=photo_id, caption=text_body, parse_mode="HTML")
            else:
                await bot.send_message(uid, text=text_body, parse_mode="HTML", disable_web_page_preview=True)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.03)

    await message.answer(
        f"📢 <b>Xabar tarqatish yakunlandi!</b>\n\n✅ Yuborildi: <b>{sent}</b>\n❌ Xatolik: <b>{failed}</b>",
        parse_mode="HTML",
        reply_markup=admin_home_kb(),
    )


# ── Mandatory Subscription ──────────────────────────────────────────────────
@router.callback_query(F.data == "admin:subs")
async def cb_admin_subs(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    enabled = (await get_setting_value(session, "force_subscribe", "true")).lower() == "true"
    channels = await list_required_channels(session, active_only=False)
    lines = []
    for c in channels:
        _, adm_status = await check_bot_admin_in_channel(bot, c.chat_identifier)
        lines.append(
            f"• {'🟢' if c.is_active else '🔴'} <b>{esc(c.title)}</b> (<code>{esc(c.chat_identifier)}</code>)\n"
            f"   └ {esc(adm_status)}"
        )
    text = (
        f"{section_banner('MAJBURIY OBUNA BOSHQARUVI')}\n\n"
        f"📌 Holat: <b>{'Yoqilgan' if enabled else 'O`chiq'}</b>\n\n"
        + ("\n".join(lines) if lines else "Hozircha kanal/guruh qo'shilmagan.")
    )
    await edit_or_answer(callback, text, admin_subs_kb(channels, enabled))
    await callback.answer()


@router.callback_query(F.data == "admin:sub_toggle_mode")
async def cb_admin_sub_toggle_mode(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    cur = (await get_setting_value(session, "force_subscribe", "true")).lower() == "true"
    await set_setting_value(session, "force_subscribe", "false" if cur else "true")
    await session.commit()
    await cb_admin_subs(callback, session, bot)


@router.callback_query(F.data.startswith("admin:sub_toggle:"))
async def cb_admin_sub_toggle_ch(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    cid = int(callback.data.split(":")[2])
    await toggle_required_channel(session, cid)
    await session.commit()
    await cb_admin_subs(callback, session, bot)


@router.callback_query(F.data.startswith("admin:sub_del:"))
async def cb_admin_sub_del_ch(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    cid = int(callback.data.split(":")[2])
    await delete_required_channel(session, cid)
    await session.commit()
    await callback.answer("🗑 O'chirildi", show_alert=True)
    await cb_admin_subs(callback, session, bot)


@router.callback_query(F.data == "admin:sub_add")
async def cb_admin_sub_add_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_required_channel)
    await edit_or_answer(
        callback,
        "➕ <b>YANGI KANAL / GURUH QO'SHISH</b>\n\n"
        "Format:\n"
        "• Ochiq kanal/guruh: <code>@username | Nomi</code>\n"
        "• Yopiq kanal/guruh: <code>-1001234567890 | Nomi | https://t.me/+havola</code>\n\n"
        "Misol: <code>@smm_boy | 📢 NEWS CHANNEL</code>",
        admin_back_kb("admin:subs"),
    )
    await callback.answer()


@router.message(AdminStates.add_required_channel)
async def msg_admin_sub_add(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    chat_id = parts[0] if len(parts) >= 1 else ""
    title = parts[1] if len(parts) >= 2 else None
    url = parts[2] if len(parts) >= 3 else None
    ok, _, msg = await add_required_channel(session, chat_id, title, url)
    await session.commit()
    await state.clear()
    enabled = (await get_setting_value(session, "force_subscribe", "true")).lower() == "true"
    channels = await list_required_channels(session, active_only=False)
    await message.answer(msg, parse_mode="HTML", reply_markup=admin_subs_kb(channels, enabled))


# ── Dedicated Quick Price Editor (Alohida Narxlar) ──────────────────────────
@router.callback_query(F.data == "admin:prices")
async def cb_admin_prices_hub(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    card = pro_card(
        "◈ Istalgan bo'lim narxini <b>2 bosishda</b> o'zgartiring",
        "◈ Yoki barcha narxlarni <b>% foizda</b> birdaniga ko'taring/tushiring",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('NARXLARNI BOSHQARISH', 'Tezkor narx tahrirlash markazi')}\n\n{card}",
        admin_prices_hub_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:price_stars")
async def cb_admin_price_stars(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    from sqlalchemy import select
    from database.models import Product

    prof_star = await session.scalar(select(Product).where(Product.external_service_id == "tg_stars_profile"))
    cur_price = prof_star.price if prof_star else Decimal("220")
    await state.set_state(AdminStates.quick_price_stars)
    card = pro_card(
        f"⭐ <b>Hozirgi 1 Star narxi:</b>  <code>{fmt_money(cur_price)}</code>",
        "◈ Yangi narx kiritilganda <b>Profilga</b> va <b>Postga Stars</b>",
        "hamda barcha 50–5 000 paketlar avtomatik yangilanadi!",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('STARS NARXI')}\n\n{card}\n\n▸ <i>1 dona Star uchun yangi narxni yozing (masalan: <code>230</code>):</i>",
        admin_back_kb("admin:prices"),
    )
    await callback.answer()


@router.message(AdminStates.quick_price_stars)
async def msg_admin_price_stars(message: Message, state: FSMContext, session: AsyncSession) -> None:
    ok, price, err = parse_positive_decimal(message.text or "", min_val=Decimal("10"))
    if not ok or price is None:
        await message.answer(err, parse_mode="HTML")
        return
    from sqlalchemy import select
    from database.models import Product

    stars_prods = (
        await session.scalars(
            select(Product).where(Product.external_service_id.in_(["tg_stars_profile", "tg_stars_post"]))
        )
    ).all()
    for sp in stars_prods:
        sp.price = price
    await session.commit()
    await state.clear()
    await message.answer(
        f"✅ 1 dona Star narxi <b>{fmt_money(price)}</b> qilib yangilandi! (50 Stars = {fmt_money(price * 50)})",
        parse_mode="HTML",
        reply_markup=admin_prices_hub_kb(),
    )


@router.callback_query(F.data.startswith("admin:price_sec:"))
async def cb_admin_price_sec(callback: CallbackQuery, session: AsyncSession) -> None:
    sec = callback.data.split(":")[2]
    cats = await list_categories_by_section(session, sec, active_only=True)
    if sec == "smm_tg":
        cats = list(cats) + list(await list_categories_by_section(session, "smm_tg_bot", active_only=True))
    if not cats:
        await callback.answer("⚠️ Bu bo'limda kategoriyalar yo'q.", show_alert=True)
        return
    if len(cats) == 1:
        prods = await list_products_by_category(session, cats[0].id, active_only=False)
        await edit_or_answer(
            callback,
            f"{section_banner('NARXNI TANLANG', cats[0].name)}\n\n▸ <i>Narxini o'zgartirmoqchi bo'lgan xizmatni bosing:</i>",
            admin_price_products_kb(prods),
        )
        await callback.answer()
        return
    await edit_or_answer(
        callback,
        f"{section_banner('KATEGORIYANI TANLANG')}\n\n▸ <i>Narxlar bo'limini tanlang:</i>",
        admin_price_categories_kb(cats),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:price_cat:"))
async def cb_admin_price_cat(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])
    prods = await list_products_by_category(session, cid, active_only=False)
    await edit_or_answer(
        callback,
        f"{section_banner('NARXNI TANLANG')}\n\n▸ <i>Narxini o'zgartirmoqchi bo'lgan xizmatni bosing:</i>",
        admin_price_products_kb(prods),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:price_set:"))
async def cb_admin_price_set_prompt(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])
    prod = await get_product(session, pid)
    if not prod:
        await callback.answer("❌ Topilmadi.", show_alert=True)
        return
    await state.set_state(AdminStates.quick_price_single)
    await state.update_data(prod_id=pid)
    card = pro_card(
        f"◈ <b>Xizmat:</b>  {esc(prod.name)}",
        f"◈ <b>Hozirgi narx:</b>  <code>{fmt_money(prod.price)}</code> / {prod.price_unit:,}",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('NARXNI O`ZGARTIRISH')}\n\n{card}\n\n▸ <i>Yangi narxni kiriting (so'm):</i>",
        admin_back_kb("admin:prices"),
    )
    await callback.answer()


@router.message(AdminStates.quick_price_single)
async def msg_admin_price_single(message: Message, state: FSMContext, session: AsyncSession) -> None:
    ok, price, err = parse_positive_decimal(message.text or "")
    if not ok or price is None:
        await message.answer(err, parse_mode="HTML")
        return
    data = await state.get_data()
    prod = await update_product_price(session, int(data["prod_id"]), price)
    await session.commit()
    await state.clear()
    if prod:
        prods = await list_products_by_category(session, prod.category_id, active_only=False)
        await message.answer(
            f"✅ <b>{esc(prod.name)}</b> narxi yangilandi: <code>{fmt_money(prod.price)}</code>",
            parse_mode="HTML",
            reply_markup=admin_price_products_kb(prods),
        )


@router.callback_query(F.data == "admin:price_bulk")
async def cb_admin_price_bulk(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.bulk_price_percent)
    card = pro_card(
        "📊 <b>Barcha xizmatlar narxini foizga o'zgartirish:</b>",
        "• Oshirish uchun: <code>+10</code> (10% qimmatlashadi)",
        "• Tushirish uchun: <code>-5</code> (5% arzonlashadi)",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('OMMAVIY NARX O`ZGARTIRISH')}\n\n{card}\n\n▸ <i>Foiz qiymatini yuboring:</i>",
        admin_back_kb("admin:prices"),
    )
    await callback.answer()


@router.message(AdminStates.bulk_price_percent)
async def msg_admin_price_bulk(message: Message, state: FSMContext, session: AsyncSession) -> None:
    raw = (message.text or "").strip().replace("%", "")
    try:
        pct = Decimal(raw)
    except Exception:
        await message.answer("❌ Noto'g'ri son. Masalan: <code>+10</code> yoki <code>-5</code>", parse_mode="HTML")
        return
    if pct <= Decimal("-90") or pct > Decimal("500"):
        await message.answer("❌ Foiz -89 dan +500 gacha bo'lishi kerak.")
        return
    cnt = await bulk_adjust_prices_percent(session, pct)
    await session.commit()
    await state.clear()
    sign = "+" if pct > 0 else ""
    await message.answer(
        f"✅ <b>{cnt} ta</b> faol xizmat narxi <b>{sign}{pct}%</b> ga yangilandi!",
        parse_mode="HTML",
        reply_markup=admin_prices_hub_kb(),
    )


# ── Admin Users Management (Adminlar) ───────────────────────────────────────
@router.callback_query(F.data == "admin:admins")
async def cb_admin_admins(callback: CallbackQuery, session: AsyncSession) -> None:
    admins = await list_admins(session)
    card = pro_card(
        f"🛡 <b>Jami adminlar:</b>  <b>{len(admins)} ta</b>",
        "👑 Superadminni o'chirib bo'lmaydi, oddiy adminlarni boshqarish mumkin.",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('ADMINLAR BOSHQARUVI')}\n\n{card}",
        admin_admins_kb(admins),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:admin_add")
async def cb_admin_add_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_admin)
    await edit_or_answer(
        callback,
        "➕ Yangi adminning <b>Telegram ID</b> raqamini yuboring (yoki <code>ID | @username</code>):",
        admin_back_kb("admin:admins"),
    )
    await callback.answer()


@router.message(AdminStates.add_admin)
async def msg_admin_add(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if not parts[0].isdigit():
        await message.answer("❌ Telegram ID faqat raqamlardan iborat bo'lishi kerak.")
        return
    tg_id = int(parts[0])
    uname = parts[1] if len(parts) > 1 else None
    await add_admin_user(session, tg_id, uname, added_by=message.from_user.id)
    await session.commit()
    await state.clear()
    admins = await list_admins(session)
    await message.answer(
        f"✅ Admin qo'shildi: <code>{tg_id}</code>",
        parse_mode="HTML",
        reply_markup=admin_admins_kb(admins),
    )


@router.callback_query(F.data.startswith("admin:admin_del:"))
async def cb_admin_del(callback: CallbackQuery, session: AsyncSession) -> None:
    aid = int(callback.data.split(":")[2])
    ok = await remove_admin_user(session, aid)
    await session.commit()
    await callback.answer("🗑 Admin o'chirildi" if ok else "❌ Superadminni o'chirib bo'lmaydi!", show_alert=True)
    await cb_admin_admins(callback, session)


# ── Settings ────────────────────────────────────────────────────────────────
@router.callback_query(F.data == "admin:settings")
async def cb_admin_settings(callback: CallbackQuery, session: AsyncSession, settings: Settings) -> None:
    maint = (await get_setting_value(session, "maintenance_mode", "false")).lower() == "true"
    ref_b = await get_setting_value(session, "referral_bonus_uzs", str(settings.referral_bonus_uzs))
    card = await get_setting_value(session, "manual_payment_card", settings.manual_payment_card)
    rate = await get_setting_value(session, "stars_to_uzs_rate", str(settings.stars_to_uzs_rate))
    sup = await get_setting_value(session, "support_username", settings.support_username)

    text = (
        f"{section_banner('BOT SOZLAMALARI')}\n\n"
        f"🛠 Texnik rejim: <b>{'Yoqilgan' if maint else 'O`chiq'}</b>\n"
        f"🎁 Referal bonusi: <b>{fmt_money(ref_b)}</b>\n"
        f"💳 Karta raqami: <code>{esc(card or 'Sozlanmagan')}</code>\n"
        f"⭐ 1 Star kursi: <b>{fmt_money(rate)}</b>\n"
        f"☎️ Support: @{esc(sup.lstrip('@'))}"
    )
    await edit_or_answer(callback, text, admin_settings_kb(maint))
    await callback.answer()


@router.callback_query(F.data == "admin:set_toggle_maint")
async def cb_admin_toggle_maint(callback: CallbackQuery, session: AsyncSession, settings: Settings) -> None:
    cur = (await get_setting_value(session, "maintenance_mode", "false")).lower() == "true"
    await set_setting_value(session, "maintenance_mode", "false" if cur else "true")
    await session.commit()
    await cb_admin_settings(callback, session, settings)


@router.callback_query(F.data.startswith("admin:set_edit:"))
async def cb_admin_set_edit(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":")[2]
    await state.set_state(AdminStates.edit_setting)
    await state.update_data(setting_key=key)
    await edit_or_answer(
        callback,
        f"⚙️ <code>{esc(key)}</code> uchun yangi qiymatni yuboring:",
        admin_back_kb("admin:settings"),
    )
    await callback.answer()


@router.message(AdminStates.edit_setting)
async def msg_admin_set_edit(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    settings: Settings,
) -> None:
    data = await state.get_data()
    key = data["setting_key"]
    val = (message.text or "").strip()
    if not val:
        await message.answer("❌ Bo'sh qiymat kiritib bo'lmaydi.")
        return
    await set_setting_value(session, key, val)
    await session.commit()
    await state.clear()
    await message.answer(
        f"✅ <code>{esc(key)}</code> yangilandi: <b>{esc(val)}</b>",
        parse_mode="HTML",
        reply_markup=admin_home_kb(),
    )
