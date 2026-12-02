from __future__ import annotations

from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import Category, Product, User
from handlers.common import edit_or_answer
from handlers.states import OrderFlow
from keyboards.inline import (
    back_to_menu_kb,
    bot_subs_submenu_kb,
    cancel_fsm_kb,
    categories_kb,
    gifts_grid_kb,
    manual_receipt_kb,
    order_confirm_kb,
    order_detail_kb,
    order_payment_methods_kb,
    payment_url_kb,
    product_detail_kb,
    products_kb,
    quick_quantity_kb,
    quick_target_kb,
    stars_amounts_kb,
    stars_premium_menu_kb,
)
from services.admin_service import get_setting_value
from services.catalog_service import (
    get_category,
    get_product,
    list_categories_by_section,
    list_products_by_category,
)
from services.notification_service import NotificationService
from services.order_service import (
    calculate_order_pricing,
    check_product_availability,
    create_order,
    get_order_by_id,
    pay_order_with_balance,
)
from services.payment_service import (
    confirm_verified_payment,
    create_payment_intent,
    get_payment_by_code,
)
from services.promo_service import validate_promo_for_order
from utils.formatting import ce, esc, fmt_money, order_status_badge, pro_card, section_banner
from utils.telegram import send_humo_payment_card
from utils.validators import parse_positive_int, validate_promo_code, validate_target_input

router = Router(name="catalog")

SECTION_TITLES = {
    "smm_tg": ("TELEGRAM SMM", "Professional Telegram rivojlantirish xizmatlari"),
    "smm_ig": ("INSTAGRAM SMM", "Sifatli obunachi, layk, reels va statistika"),
    "smm_tt": ("TIKTOK SMM", "TikTok trend, obunachi va ko'rishlar"),
    "smm_uz": ("UZBEK XIZMATLAR", "O'zbekistonlik jonli auditoriya xizmatlari"),
    "nft": ("NFT MARKET", "Kolleksion raqamli aktivlar bozori"),
    "stars": ("TELEGRAM STARS", "Tezkor va arzon Telegram Stars xizmatlari"),
    "premium": ("TELEGRAM PREMIUM", "Rasmiy Telegram Premium obunalari"),
    "gifts": ("ODDIY GIFTLAR", "Telegram sovg'alarini arzon narxda xarid qiling!"),
}


@router.callback_query(F.data == "menu:stars_premium")
async def cb_stars_premium_hub(callback: CallbackQuery) -> None:
    card = pro_card(
        f"{ce('star', '⭐')} <b>Profilga Stars</b> — shaxsiy hisobingizga",
        f"{ce('note', '📝')} <b>Postga Stars</b> — kanal va guruh postlariga",
        f"{ce('diamond', '💎')} <b>Telegram Premium</b> — 1, 3, 6 va 12 oylik",
    )
    text = (
        f"{section_banner('STARS & PREMIUM', icon='star')}\n\n"
        f"{card}\n\n"
        f"{ce('bolt', '▸')} <i>Yo'nalishni tanlang:</i>"
    )
    await edit_or_answer(callback, text, stars_premium_menu_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("stars_mode:"))
async def cb_stars_mode(callback: CallbackQuery, session: AsyncSession) -> None:
    mode = callback.data.split(":", 1)[1]
    ext_id = "tg_stars_post" if mode == "post" else "tg_stars_profile"
    prod = await session.scalar(
        select(Product).where(Product.external_service_id == ext_id, Product.is_active.is_(True))
    )
    if not prod:
        await callback.answer("⚠️ Stars xizmati vaqtincha mavjud emas.", show_alert=True)
        return

    mode_label = f"{ce('note', '📝')} Postga Stars" if mode == "post" else f"{ce('user', '👤')} Profilga Stars"
    card = pro_card(
        f"{ce('star', '◈')} <b>Yo'nalish:</b>  {mode_label}",
        f"{ce('bolt', '◈')} <b>Oraliq:</b>  <code>{prod.min_quantity:,} – {prod.max_quantity:,} Stars</code>",
    )
    text = (
        f"{section_banner('TELEGRAM STARS', icon='star')}\n\n"
        f"{card}\n\n"
        f"{ce('star', '▸')} <i>Kerakli Stars miqdorini tanlang:</i>"
    )
    await edit_or_answer(callback, text, stars_amounts_kb(prod.id, prod.price))
    await callback.answer()


@router.callback_query(F.data.startswith("stars_pack:"))
async def cb_stars_pack_selected(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    _, prod_id_str, qty_str = callback.data.split(":", 2)
    prod = await get_product(session, int(prod_id_str))
    qty = int(qty_str)
    if not prod:
        await callback.answer("❌ Xizmat topilmadi.", show_alert=True)
        return

    await state.clear()
    await state.update_data(product_id=prod.id, quantity=qty, promo_code=None)
    await state.set_state(OrderFlow.waiting_target)

    total = Decimal(qty) * Decimal(prod.price)
    card = pro_card(
        f"{ce('star', '◈')} <b>Xizmat:</b>  {esc(prod.name)}",
        f"{ce('bolt', '◈')} <b>Miqdor:</b>  <code>{qty:,} Stars</code>",
        f"{ce('money', '◈')} <b>Summa:</b>  <code>{fmt_money(total)}</code>",
        f"{ce('user', '◈')} <b>Namuna:</b>  <code>{esc(prod.input_placeholder)}</code>",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('BUYURTMA', 'Qabul qiluvchi manzilini kiriting', icon='star')}\n\n"
        f"{card}\n\n"
        f"{ce('edit', '▸')} <b>{esc(prod.input_label)}</b> ni yuboring:",
        quick_target_kb(db_user.username, prod.input_type),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("stars_custom:"))
async def cb_stars_custom_qty(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    prod_id = int(callback.data.split(":", 1)[1])
    prod = await get_product(session, prod_id)
    if not prod:
        await callback.answer("❌ Xizmat topilmadi.", show_alert=True)
        return
    await state.clear()
    await state.update_data(product_id=prod.id, promo_code=None)
    await state.set_state(OrderFlow.waiting_quantity)
    card = pro_card(
        f"{ce('star', '◈')} <b>Xizmat:</b>  {esc(prod.name)}",
        f"{ce('bolt', '◈')} <b>Oraliq:</b>  <code>{prod.min_quantity:,} – {prod.max_quantity:,} Stars</code>",
        f"{ce('money', '◈')} <b>1 Star narxi:</b>  <code>{fmt_money(prod.price)}</code>",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('STARS MIQDORI', icon='star')}\n\n{card}\n\n{ce('edit', '▸')} <i>Kerakli Stars sonini kiriting:</i>",
        cancel_fsm_kb("menu:stars_premium"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sec:"))
async def cb_section(callback: CallbackQuery, session: AsyncSession) -> None:
    section_type = callback.data.split(":", 1)[1]
    title, subtitle = SECTION_TITLES.get(section_type, ("KATALOG", "Bo'limni tanlang"))

    if section_type == "nft":
        card = pro_card(
            f"{ce('warn', '🛠')} <b>Ta'mirlash jarayonida!</b>",
            f"{ce('diamond', '💠')} Tez orada yangi kolleksiyalar va qulay narxlar bilan qo'shiladi.",
        )
        await edit_or_answer(
            callback,
            f"{section_banner('NFT MARKET', 'Tez orada ishga tushadi', icon='diamond')}\n\n{card}",
            back_to_menu_kb(),
        )
        await callback.answer()
        return

    cats = await list_categories_by_section(session, section_type, active_only=True)
    if not cats:
        await edit_or_answer(
            callback,
            f"{section_banner(title, subtitle)}\n\n⚠️ Hozircha ushbu bo'limda faol xizmatlar yo'q.",
            back_to_menu_kb(),
        )
        await callback.answer()
        return

    if section_type == "gifts":
        target_cat = next((c for c in cats if c.slug == "tg-gifts-direct"), cats[0])
        prods = await list_products_by_category(session, target_cat.id, active_only=True)
        card = pro_card(
            f"{ce('gift', '✨')} <b>Rasmiy Telegram giftlari</b>",
            f"{ce('bolt', '⚡')} Arzon narx va tezkor yetkazish.",
        )
        await edit_or_answer(
            callback,
            f"{section_banner('ODDIY GIFTLAR', icon='gift')}\n\n{card}\n\n{ce('gift', '🎁')} <b>Sovg'ani tanlang:</b>",
            gifts_grid_kb(prods),
        )
        await callback.answer()
        return

    if section_type == "premium":
        target_cat = next((c for c in cats if c.slug == "tg-premium-direct"), cats[0])
        prods = await list_products_by_category(session, target_cat.id, active_only=True)
        card = pro_card(
            f"{ce('diamond', '💎')} <b>Rasmiy Telegram Premium</b>",
            f"{ce('bolt', '⚡')} 1, 3, 6 va 12 oylik obunalar — tezkor ulanish.",
        )
        await edit_or_answer(
            callback,
            f"{section_banner('TELEGRAM PREMIUM', icon='diamond')}\n\n{card}\n\n{ce('bolt', '▸')} <i>Muddatni tanlang:</i>",
            products_kb(prods, "premium", direct_buy=True),
        )
        await callback.answer()
        return

    sec_icon_map = {
        "smm_tg": "tg",
        "smm_ig": "ig",
        "smm_tt": "tt",
        "smm_uz": "uz",
    }
    text = f"{section_banner(title, subtitle, icon=sec_icon_map.get(section_type, 'diamond'))}\n\n{ce('bolt', '▸')} <i>Kerakli bo'limni tanlang:</i>"
    await edit_or_answer(callback, text, categories_kb(cats))
    await callback.answer()


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(callback: CallbackQuery, session: AsyncSession) -> None:
    cat_id = int(callback.data.split(":", 1)[1])
    cat = await get_category(session, cat_id)
    if not cat or not cat.is_active:
        await callback.answer("❌ Kategoriya topilmadi yoki yopiq.", show_alert=True)
        return

    prods = await list_products_by_category(session, cat_id, active_only=True)

    if cat.slug == "tg-bot-start":
        subcats = await list_categories_by_section(session, "smm_tg_bot", active_only=True)
        card = pro_card(
            f"{ce('bot', '🤖')} <b>Bot uchun ( Obunachilar ) bo'limiga xush kelibsiz!</b>",
            f"{ce('bolt', '⚡')} Jonli, Premium va Davlatlar bo'yicha bot /start obunachilari.",
        )
        text = (
            f"{section_banner('BOT UCHUN OBUNACHILAR', icon='bot')}\n\n"
            f"{card}\n\n"
            f"{ce('bolt', '▸')} <i>Kerakli bo'limni tanlang:</i>"
        )
        await edit_or_answer(
            callback,
            text,
            bot_subs_submenu_kb(prods[0] if prods else None, subcats),
        )
        await callback.answer()
        return

    if not prods:
        await edit_or_answer(
            callback,
            f"{section_banner(cat.name, cat.description)}\n\n⚠️ Hozircha ushbu kategoriyada mahsulotlar mavjud emas.",
            categories_kb(await list_categories_by_section(session, cat.section_type)),
        )
        await callback.answer()
        return

    back_cb: str | None = None
    if cat.section_type == "smm_tg_bot":
        parent_bot_cat = await session.scalar(select(Category).where(Category.slug == "tg-bot-start"))
        if parent_bot_cat:
            back_cb = f"cat:{parent_bot_cat.id}"

    text = (
        f"{section_banner(cat.name, 'Narxlar 1000 tasi uchun berilgan' if cat.section_type.startswith('smm') else cat.description, icon='bolt')}\n\n"
        f"{ce('bolt', '▸')} <i>Quyidagi xizmatlardan birini tanlang:</i>"
    )
    await edit_or_answer(callback, text, products_kb(prods, cat.section_type, back_cb=back_cb))
    await callback.answer()


@router.callback_query(F.data.startswith("prod:"))
async def cb_product_detail(callback: CallbackQuery, session: AsyncSession) -> None:
    prod_id = int(callback.data.split(":", 1)[1])
    prod = await get_product(session, prod_id)
    if not prod:
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return

    avail, reason = await check_product_availability(session, prod)
    delivery_label = f"{ce('bolt', '⚡')} Avtomatik (API)" if prod.delivery_type == "api" else f"{ce('user', '👨‍💻')} Operator orqali"
    unit_info = f" • 1 000 tasi uchun" if prod.price_unit >= 1000 else (" • 1 dona uchun" if prod.price_unit == 1 else f" • {prod.price_unit:,} dona")
    status_line = f"{ce('ok', '🟢')} Buyurtma uchun tayyor" if avail else f"{ce('cancel', '🔴')} Vaqtincha mavjud emas\n<i>{esc(reason)}</i>"

    card = pro_card(
        f"{ce('diamond', '💠')} <b>{esc(prod.name)}</b>",
        f"{ce('money', '◈')} <b>Narx:</b>  <code>{fmt_money(prod.price)}</code>{unit_info}",
        f"{ce('bolt', '◈')} <b>Miqdor:</b>  <code>{prod.min_quantity:,} – {prod.max_quantity:,}</code>",
        f"{ce('rocket', '◈')} <b>Yetkazish:</b>  {delivery_label}",
        f"{ce('ok', '◈')} <b>Holat:</b>  {status_line}",
    )
    text = (
        f"{section_banner('XIZMAT TAFSILOTI', icon='diamond')}\n\n"
        f"{card}\n\n"
        f"{ce('note', '▸')} <i>{esc(prod.description)}</i>"
    )
    await edit_or_answer(callback, text, product_detail_kb(prod.id, prod.category_id, available=avail))
    await callback.answer()


@router.callback_query(F.data.startswith("buy:"))
async def cb_start_order(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    prod_id = int(callback.data.split(":", 1)[1])
    prod = await get_product(session, prod_id)
    if not prod:
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return

    avail, reason = await check_product_availability(session, prod)
    if not avail:
        await callback.answer(reason[:190], show_alert=True)
        return

    await state.clear()
    await state.update_data(product_id=prod.id, promo_code=None)
    await state.set_state(OrderFlow.waiting_target)

    cat = await get_category(session, prod.category_id)
    back_cb = f"prod:{prod.id}"
    if cat and cat.section_type == "gifts":
        back_cb = "sec:gifts"
    elif cat and cat.section_type == "premium":
        back_cb = "sec:premium"

    if prod.input_type == "username":
        is_gift = bool(cat and cat.section_type == "gifts")
        is_prem = bool(cat and cat.section_type == "premium")
        short_desc = (prod.description or "").split("(")[0].strip()
        item_title = f"{prod.name} ({short_desc})" if is_gift and short_desc else (f"Telegram Premium — {prod.name}" if is_prem else prod.name)
        user_ref = f"@{db_user.username.lstrip('@')}" if db_user.username else f"ID: {db_user.telegram_id}"
        label_key = "Sovg'a" if is_gift else ("Tarif" if is_prem else "Xizmat")
        item_icon = "gift" if is_gift else ("diamond" if is_prem else "star")
        card = pro_card(
            f"{ce(item_icon, '◈')} <b>{label_key}:</b>  {esc(item_title)}",
            f"{ce('money', '◈')} <b>Narx:</b>  <code>{fmt_money(prod.price)}</code>",
            f"{ce('user', '◈')} <b>Hisobingiz:</b>  <code>{esc(user_ref)}</code>",
        )
        banner_title = "SOVG'A YUBORISH" if is_gift else ("TELEGRAM PREMIUM" if is_prem else "QABUL QILUVCHI")
        prompt_head = f"{ce('gift', '🎁')} <b>Kimga yuboramiz?</b>" if is_gift else f"{ce('user', '🎯')} <b>Kimga rasmiylashtiramiz?</b>"
        text = (
            f"{section_banner(banner_title, icon=item_icon)}\n\n"
            f"{card}\n\n"
            f"{prompt_head}"
        )
    else:
        card = pro_card(
            f"{ce('rocket', '◈')} <b>Xizmat:</b>  {esc(prod.name)}",
            f"{ce('bolt', '◈')} <b>Namuna:</b>  <code>{esc(prod.input_placeholder)}</code>",
        )
        text = (
            f"{section_banner('BUYURTMA', icon='rocket')}\n\n"
            f"{card}\n\n"
            f"{ce('edit', '▸')} <b>{esc(prod.input_label)}</b> ni yuboring:"
        )
    await edit_or_answer(callback, text, quick_target_kb(db_user.username, prod.input_type, back_cb=back_cb))
    await callback.answer()


@router.callback_query(OrderFlow.waiting_target, F.data == "quick_target:self")
async def cb_order_target_self(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return
    target = f"@{db_user.username.lstrip('@')}" if db_user.username else f"ID: {db_user.telegram_id}"
    await state.update_data(target_input=target)

    preselected_qty = data.get("quantity")
    if preselected_qty:
        await _show_order_confirmation(
            callback, state, session, prod, quantity=int(preselected_qty), target=target, user=db_user
        )
        await callback.answer()
        return

    if prod.min_quantity == 1 and prod.max_quantity == 1:
        await state.update_data(quantity=1)
        await _show_order_confirmation(callback, state, session, prod, quantity=1, target=target, user=db_user)
        await callback.answer()
        return
    await state.set_state(OrderFlow.waiting_quantity)
    await edit_or_answer(
        callback,
        f"🎯 Manzil: <code>{esc(target)}</code>\n\n"
        f"🔢 Kerakli miqdorni tanlang yoki yozing (<b>{prod.min_quantity:,}</b> – <b>{prod.max_quantity:,}</b>):",
        quick_quantity_kb(prod.min_quantity, prod.max_quantity, prod.price_unit),
    )
    await callback.answer()


@router.callback_query(OrderFlow.waiting_target, F.data == "quick_target:other")
async def cb_order_target_other(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return
    card = pro_card(
        f"{ce('user', '◈')} <b>Xizmat:</b>  {esc(prod.name)}",
        f"{ce('money', '◈')} <b>Narx:</b>  <code>{fmt_money(prod.price)}</code>",
        f"{ce('bolt', '◈')} <b>Namuna:</b>  <code>{esc(prod.input_placeholder)}</code>",
    )
    await edit_or_answer(
        callback,
        f"{section_banner('QABUL QILUVCHI', icon='people')}\n\n"
        f"{card}\n\n"
        f"{ce('edit', '▸')} <b>{esc(prod.input_label)}</b> ni yozib yuboring:",
        cancel_fsm_kb(f"buy:{prod.id}"),
    )
    await callback.answer()


@router.message(OrderFlow.waiting_target)
async def msg_order_target(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await message.answer("❌ Mahsulot topilmadi.", reply_markup=back_to_menu_kb())
        return

    ok, cleaned, err = validate_target_input(message.text or "", prod.input_type)
    if not ok:
        await message.answer(err, parse_mode="HTML", reply_markup=quick_target_kb(db_user.username, prod.input_type))
        return

    await state.update_data(target_input=cleaned)

    # If quantity was preselected (e.g. Stars pack) OR min==max==1 (e.g. Gifts/Premium), go straight to confirmation
    preselected_qty = data.get("quantity")
    if preselected_qty:
        await _show_order_confirmation(
            message, state, session, prod, quantity=int(preselected_qty), target=cleaned, user=db_user
        )
        return

    if prod.min_quantity == 1 and prod.max_quantity == 1:
        await state.update_data(quantity=1)
        await _show_order_confirmation(message, state, session, prod, quantity=1, target=cleaned, user=db_user)
        return

    await state.set_state(OrderFlow.waiting_quantity)
    await message.answer(
        f"🔢 Kerakli miqdorni tanlang yoki kiriting (<b>{prod.min_quantity:,}</b> dan <b>{prod.max_quantity:,}</b> gacha):",
        parse_mode="HTML",
        reply_markup=quick_quantity_kb(prod.min_quantity, prod.max_quantity, prod.price_unit),
    )


@router.callback_query(OrderFlow.waiting_quantity, F.data.startswith("quick_qty:"))
async def cb_order_quick_qty(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    qty = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return
    if qty < prod.min_quantity or qty > prod.max_quantity:
        await callback.answer("❌ Noto'g'ri miqdor.", show_alert=True)
        return
    await state.update_data(quantity=qty)
    await _show_order_confirmation(
        callback,
        state,
        session,
        prod,
        quantity=qty,
        target=data["target_input"],
        promo_code=data.get("promo_code"),
        user=db_user,
    )
    await callback.answer()


@router.message(OrderFlow.waiting_quantity)
async def msg_order_quantity(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await message.answer("❌ Mahsulot topilmadi.", reply_markup=back_to_menu_kb())
        return

    ok, qty, err = parse_positive_int(message.text or "", prod.min_quantity, prod.max_quantity)
    if not ok or qty is None:
        await message.answer(err, parse_mode="HTML", reply_markup=cancel_fsm_kb())
        return

    await state.update_data(quantity=qty)
    if data.get("target_input"):
        await _show_order_confirmation(
            message,
            state,
            session,
            prod,
            quantity=qty,
            target=data["target_input"],
            promo_code=data.get("promo_code"),
            user=db_user,
        )
    else:
        await state.set_state(OrderFlow.waiting_target)
        card = pro_card(
            f"◈ <b>Xizmat:</b>  {esc(prod.name)}",
            f"◈ <b>Miqdor:</b>  <code>{qty:,}</code>",
            f"◈ <b>Namuna:</b>  <code>{esc(prod.input_placeholder)}</code>",
        )
        await message.answer(
            f"{section_banner('MANZIL KIRITISH')}\n\n{card}\n\n▸ <b>{esc(prod.input_label)}</b> ni yuboring:",
            parse_mode="HTML",
            reply_markup=quick_target_kb(db_user.username, prod.input_type),
        )


async def _show_order_confirmation(
    event: Message | CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    prod,
    quantity: int,
    target: str,
    promo_code: str | None = None,
    user: User | None = None,
) -> None:
    await state.set_state(OrderFlow.confirm_order)
    _, subtotal, _, _ = calculate_order_pricing(prod, quantity)
    discount = Decimal("0.00")
    promo_line = ""
    if promo_code and user:
        ok, _, disc, _ = await validate_promo_for_order(session, user, promo_code, subtotal)
        if ok:
            discount = disc
            promo_line = f"\n🎟 Promo-kod ({esc(promo_code)}): <b>-{fmt_money(discount)}</b>"

    _, subtotal, discount, final_total = calculate_order_pricing(prod, quantity, discount)

    card = pro_card(
        f"{ce('rocket', '◈')} <b>Xizmat:</b>  {esc(prod.name)}",
        f"{ce('user', '◈')} <b>Manzil:</b>  <code>{esc(target)}</code>",
        f"{ce('bolt', '◈')} <b>Miqdor:</b>  <code>{quantity:,}</code>",
        f"{ce('money', '◈')} <b>Asosiy narx:</b>  <code>{fmt_money(subtotal)}</code>{promo_line}",
        f"{ce('ok', '⚡')} <b>Jami to'lov:</b>  <code>{fmt_money(final_total)}</code>",
    )
    text = f"{section_banner('BUYURTMANI TASDIQLASH', 'Yakuniy tekshiruv', icon='ok')}\n\n{card}"
    await edit_or_answer(event, text, order_confirm_kb(has_promo=bool(promo_code and discount > 0)))


@router.callback_query(OrderFlow.confirm_order, F.data == "ord_flow:promo")
async def cb_order_promo_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(OrderFlow.waiting_promo)
    await edit_or_answer(
        callback,
        "🎟 Chegirma promo-kodingizni kiriting:",
        cancel_fsm_kb(),
    )
    await callback.answer()


@router.message(OrderFlow.waiting_promo)
async def msg_order_promo(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    ok_fmt, code, err = validate_promo_code(message.text or "")
    if not ok_fmt:
        await message.answer(err, parse_mode="HTML", reply_markup=cancel_fsm_kb())
        return

    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    qty = int(data["quantity"])
    _, subtotal, _, _ = calculate_order_pricing(prod, qty)
    ok, _, _, msg = await validate_promo_for_order(session, db_user, code, subtotal)
    if not ok:
        await state.set_state(OrderFlow.confirm_order)
        await message.answer(msg, parse_mode="HTML")
        await _show_order_confirmation(message, state, session, prod, qty, data["target_input"], None, db_user)
        return

    await state.update_data(promo_code=code)
    await message.answer(msg, parse_mode="HTML")
    await _show_order_confirmation(message, state, session, prod, qty, data["target_input"], code, db_user)


@router.callback_query(OrderFlow.confirm_order, F.data == "ord_flow:confirm")
async def cb_order_create_and_choose_payment(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
) -> None:
    data = await state.get_data()
    prod = await get_product(session, data["product_id"])
    if not prod:
        await state.clear()
        await callback.answer("❌ Mahsulot topilmadi.", show_alert=True)
        return

    ok, order, msg = await create_order(
        session=session,
        user=db_user,
        product=prod,
        quantity=int(data["quantity"]),
        target_input=data["target_input"],
        promo_code_str=data.get("promo_code"),
    )
    if not ok or not order:
        await state.clear()
        await edit_or_answer(callback, f"{section_banner('XATOLIK')}\n\n{msg}", back_to_menu_kb())
        await callback.answer()
        return

    await session.commit()
    await state.clear()

    can_balance = Decimal(db_user.balance) >= Decimal(order.total_amount)
    pay_card = pro_card(
        f"{ce('rocket', '◈')} <b>Buyurtma ID:</b>  <code>{esc(order.order_code)}</code>",
        f"{ce('money', '◈')} <b>To'lov summasi:</b>  <code>{fmt_money(order.total_amount)}</code>",
        f"{ce('bolt', '◈')} <b>Balansingiz:</b>  <code>{fmt_money(db_user.balance)}</code>",
    )
    text = (
        f"{section_banner('TO`LOV USULI', icon='money')}\n\n"
        f"{pay_card}\n\n"
        f"{ce('bolt', '▸')} <i>Quyidagi usullardan birini tanlang:</i>"
    )
    await edit_or_answer(
        callback,
        text,
        order_payment_methods_kb(
            order.id,
            can_balance,
            click_enabled=settings.is_click_configured,
            payme_enabled=settings.is_payme_configured,
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pay_ord:"))
async def cb_pay_order(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    settings: Settings,
    bot: Bot,
) -> None:
    _, method, order_id_str = callback.data.split(":", 2)
    order = await get_order_by_id(session, int(order_id_str))
    if not order or order.user_id != db_user.id:
        await callback.answer("❌ Buyurtma topilmadi.", show_alert=True)
        return

    notifier = NotificationService(bot, settings)

    if method == "balance":
        ok, msg = await pay_order_with_balance(session, settings, db_user, order, notifier=notifier)
        await session.commit()
        await edit_or_answer(
            callback,
            f"{section_banner('BUYURTMA TO`LOVI')}\n\n{msg}\n\n"
            f"📦 ID: <code>{esc(order.order_code)}</code>\n"
            f"📌 Holat: {order_status_badge(order.status)}",
            order_detail_kb(order),
        )
        await callback.answer()
        return

    ok, payment, init_res, msg = await create_payment_intent(
        session=session,
        settings=settings,
        user=db_user,
        amount_uzs=order.total_amount,
        method=method,
        purpose="order_payment",
        order=order,
    )
    if not ok or not payment or not init_res:
        await callback.answer(msg[:190], show_alert=True)
        return

    await session.commit()

    if method == "stars" and init_res.stars_amount:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title=f"SMM BOY BOT | {order.order_code}",
            description=f"Buyurtma {order.order_code} uchun to'lov",
            payload=payment.payment_code,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="Telegram Stars", amount=init_res.stars_amount)],
        )
        await callback.answer("⭐ Telegram Stars hisob-fakturasi yuborildi!")
        return

    if method in {"click", "payme"} and init_res.payment_url:
        await edit_or_answer(
            callback,
            f"{section_banner('TO`LOV HAVOLASI')}\n\n{init_res.instructions}\n\n"
            f"📦 Buyurtma: <code>{esc(order.order_code)}</code>\n"
            f"💳 To'lov kodi: <code>{esc(payment.payment_code)}</code>",
            payment_url_kb(init_res.payment_url, back_cb=f"ord_view:{order.id}"),
        )
        await callback.answer()
        return

    if method == "manual":
        sup = await get_setting_value(session, "support_username", settings.support_username)
        await send_humo_payment_card(
            bot=bot,
            chat_id=callback.from_user.id,
            caption=init_res.instructions,
            reply_markup=manual_receipt_kb(payment.id, sup),
        )
        await callback.answer("💳 HUMO karta rekvizitlari yuborildi!")


@router.pre_checkout_query()
async def on_pre_checkout(pre_checkout: PreCheckoutQuery, session: AsyncSession) -> None:
    """Official Telegram Stars pre-checkout verification before Telegram charges Stars."""
    payment = await get_payment_by_code(session, pre_checkout.invoice_payload)
    if not payment or payment.method != "stars" or payment.status != "Pending":
        await pre_checkout.answer(ok=False, error_message="To'lov topilmadi yoki muddati o'tgan.")
        return
    if payment.stars_amount != pre_checkout.total_amount or pre_checkout.currency != "XTR":
        await pre_checkout.answer(ok=False, error_message="To'lov summasi mos kelmadi.")
        return
    await pre_checkout.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(
    message: Message,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    """Official Telegram Stars payment confirmation handler."""
    sp = message.successful_payment
    if not sp:
        return
    payment = await get_payment_by_code(session, sp.invoice_payload)
    if not payment:
        await message.answer("⚠️ To'lov yozuvi topilmadi. Qo'llab-quvvatlashga murojaat qiling.")
        return

    notifier = NotificationService(bot, settings)
    ok, msg = await confirm_verified_payment(
        session=session,
        settings=settings,
        payment=payment,
        provider_transaction_id=f"xtr_{sp.telegram_payment_charge_id}",
        notifier=notifier,
    )
    await session.commit()
    await message.answer(
        f"⭐ <b>Telegram Stars to'lovi:</b> {msg}",
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
