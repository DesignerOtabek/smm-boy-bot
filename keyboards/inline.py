from __future__ import annotations

from decimal import Decimal
from typing import Iterable, List, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.models import Category, Order, Product
from utils.formatting import CUSTOM_EMOJI_IDS, fmt_money


def _btn(
    text: str,
    style: Optional[str] = None,
    icon: Optional[str] = None,
    **kwargs,
) -> InlineKeyboardButton:
    """Create an InlineKeyboardButton with Bot API 9.4 color style and custom emoji icon."""
    extra: dict[str, str] = {}
    if style:
        extra["style"] = style
    if icon:
        extra["icon_custom_emoji_id"] = CUSTOM_EMOJI_IDS.get(icon, icon)
    return InlineKeyboardButton(text=text, **extra, **kwargs)


def main_menu_kb(is_admin: bool = False) -> InlineKeyboardMarkup:
    """Modern colored + custom-emoji SMM BOY PRO Main Menu (Bot API 9.4)."""
    builder = InlineKeyboardBuilder()
    builder.row(
        _btn("Telegram", style="primary", icon="tg", callback_data="sec:smm_tg"),
        _btn("Instagram", style="primary", icon="ig", callback_data="sec:smm_ig"),
    )
    builder.row(
        _btn("TikTok", style="success", icon="tt", callback_data="sec:smm_tt"),
        _btn("Uzbek Xizmatlar", style="success", icon="uz", callback_data="sec:smm_uz"),
    )
    builder.row(
        _btn("Stars | Premium", style="success", icon="star", callback_data="menu:stars_premium"),
        _btn("Oddiy giftlar", style="success", icon="gift", callback_data="sec:gifts"),
    )
    builder.row(
        _btn("NFT Market", style="primary", icon="diamond", callback_data="sec:nft"),
        _btn("Hisob to'ldirish", style="success", icon="money", callback_data="bal:topup"),
    )
    builder.row(
        _btn("Buyurtmalar", style="primary", icon="rocket", callback_data="menu:orders:0"),
        _btn("Profil", style="primary", icon="user", callback_data="menu:profile"),
    )
    builder.row(
        _btn("Promo-kod", style="success", icon="ticket", callback_data="menu:promo"),
        _btn("Referal", style="success", icon="handshake", callback_data="menu:referral"),
    )
    builder.row(
        _btn("Support", style="primary", icon="crown", callback_data="menu:support"),
    )
    if is_admin:
        builder.row(_btn("Admin Panel", style="danger", icon="bot", callback_data="admin:home"))
    return builder.as_markup()


def back_to_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Bosh menyu", style="success", icon="home", callback_data="menu:home"))
    return builder.as_markup()


def cancel_fsm_kb(back_callback: str = "menu:home") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Bekor qilish", style="danger", icon="cancel", callback_data=f"fsm_cancel:{back_callback}"))
    return builder.as_markup()


def stars_premium_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _btn("Profilga Stars", style="primary", icon="star", callback_data="stars_mode:profile"),
        _btn("Postga Stars", style="success", icon="note", callback_data="stars_mode:post"),
    )
    builder.row(
        _btn("Telegram Premium (1 / 3 / 6 / 12 oy)", style="primary", icon="diamond", callback_data="sec:premium"),
    )
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:home"))
    return builder.as_markup()


def stars_amounts_kb(product_id: int, unit_price: Decimal) -> InlineKeyboardMarkup:
    """2-column Stars packages from 50 to 5,000 calculated live from product price."""
    builder = InlineKeyboardBuilder()
    packs = [50, 100, 150, 200, 250, 300, 500, 1000, 2000, 5000]
    row_btns: List[InlineKeyboardButton] = []
    for qty in packs:
        total = (Decimal(qty) * Decimal(unit_price)).quantize(Decimal("1"))
        price_str = f"{int(total):,}".replace(",", " ")
        qty_str = f"{qty:,}".replace(",", " ")
        row_btns.append(
            _btn(
                f"{qty_str} — {price_str} so'm",
                style="primary",
                icon="star",
                callback_data=f"stars_pack:{product_id}:{qty}",
            )
        )
        if len(row_btns) == 2:
            builder.row(*row_btns)
            row_btns = []
    if row_btns:
        builder.row(*row_btns)
    builder.row(_btn("Boshqa miqdor kiriting", style="primary", icon="edit", callback_data=f"stars_custom:{product_id}"))
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:stars_premium"))
    return builder.as_markup()


_GIFT_EXT_ICONS = {
    "gift_heart_15": ("gift_heart", "💝"),
    "gift_bear_15": ("gift_bear", "🧸"),
    "gift_box_25": ("gift_box", "🎁"),
    "gift_rose_25": ("gift_rose", "🌹"),
    "gift_cake_50": ("gift_cake", "🎂"),
    "gift_bouquet_50": ("gift_bouquet", "💐"),
    "gift_rocket_50": ("gift_rocket", "🚀"),
    "gift_champagne_50": ("gift_champagne", "🍾"),
    "gift_ribbon_50": ("gift_ribbon", "🎀"),
    "gift_tree_50": ("gift_tree", "🎄"),
    "gift_trophy_100": ("gift_trophy", "🏆"),
    "gift_ring_100": ("gift_ring", "💍"),
    "gift_diamond_100": ("gift_diamond", "💎"),
}


def gifts_grid_kb(products: Iterable[Product]) -> InlineKeyboardMarkup:
    """2-column Premium custom-emoji colored grid of Oddiy giftlar."""
    builder = InlineKeyboardBuilder()
    row_btns: List[InlineKeyboardButton] = []
    for prod in products:
        price_num = f"{int(prod.price):,}".replace(",", " ") if prod.price == prod.price.to_integral_value() else f"{prod.price:,.0f}"
        ext = prod.external_service_id or ""
        icon_key, raw_prefix = _GIFT_EXT_ICONS.get(ext, ("gift", ""))
        clean_name = prod.name.removeprefix(raw_prefix).strip() if raw_prefix and prod.name.startswith(raw_prefix) else prod.name
        row_btns.append(
            _btn(
                f"{clean_name} — {price_num}",
                style="primary",
                icon=icon_key,
                callback_data=f"buy:{prod.id}",
            )
        )
        if len(row_btns) == 2:
            builder.row(*row_btns)
            row_btns = []
    if row_btns:
        builder.row(*row_btns)
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:home"))
    return builder.as_markup()


_CATEGORY_ICONS = {
    "tg-group-chat": "chat",
    "tg-subs-best": "ok",
    "tg-subs-cheap": "bolt",
    "tg-views": "eyes",
    "tg-reactions": "heart",
    "tg-bot-start": "bot",
    "tg-premium-subs": "diamond",
    "tg-boost": "fire",
    "tg-uzbek-cheap": "uz",
    "tg-stories": "rocket",
    "tg-bot-premium": "star",
    "tg-bot-countries": "rocket",
}

_SECTION_ICONS = {
    "smm_tg": "tg",
    "smm_ig": "ig",
    "smm_tt": "tt",
    "smm_uz": "uz",
    "stars": "star",
    "premium": "diamond",
    "gifts": "gift",
}


def categories_kb(categories: Iterable[Category]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    styles = ("primary", "success")
    for idx, cat in enumerate(categories):
        icon = _CATEGORY_ICONS.get(cat.slug) or _SECTION_ICONS.get(cat.section_type)
        label = cat.name if icon else f"{cat.icon}  {cat.name}"
        builder.row(
            _btn(
                label,
                style=styles[idx % 2],
                icon=icon,
                callback_data=f"cat:{cat.id}",
            )
        )
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:home"))
    return builder.as_markup()


def bot_subs_submenu_kb(
    main_prod: Optional[Product],
    subcats: Iterable[Category],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    styles = ("primary", "success")
    row_idx = 0
    if main_prod:
        clean_name = main_prod.name.lstrip("👥 ").strip()
        builder.row(
            _btn(
                f"{clean_name}  •  {fmt_money(main_prod.price)}",
                style=styles[row_idx % 2],
                icon="bot",
                callback_data=f"prod:{main_prod.id}",
            )
        )
        row_idx += 1
    for sc in subcats:
        icon = _CATEGORY_ICONS.get(sc.slug, "star")
        builder.row(
            _btn(
                sc.name,
                style=styles[row_idx % 2],
                icon=icon,
                callback_data=f"cat:{sc.id}",
            )
        )
        row_idx += 1
    builder.row(
        _btn("Orqaga", style="success", icon="back", callback_data="sec:smm_tg"),
        _btn("Menyu", style="primary", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


_PRODUCT_EXT_ICONS = {
    "view_1post": "eyes",
    "view_auto_old": "eyes",
    "view_auto_new": "eyes",
    "react_pos": "heart",
    "react_neg": "thumbsdown",
    "react_fast1": "fire",
    "react_fast2": "fire",
    "react_fast3": "thumbsdown",
    "react_like": "thumbsup",
    "react_dislike": "thumbsdown",
    "react_heart": "heart",
    "react_fire": "fire",
    "react_star": "star",
    "react_party": "celebrate",
    "react_love": "heart",
    "react_clap": "ok",
    "react_grin": "celebrate",
    "react_cry": "warn",
    "react_poop": "thumbsdown",
    "react_vomit": "thumbsdown",
    "bot_subs": "bot",
    "bot_pm_30": "star",
    "bot_pm_90": "star",
    "bot_pm_365": "star",
}


def _resolve_product_icon(prod: Product, section_type: str) -> tuple[Optional[str], str]:
    ext = prod.external_service_id or ""
    if section_type == "premium":
        return "diamond", prod.name.lstrip("💎 ").strip()
    if ext.startswith("kaf_"):
        return "recycle", prod.name
    if ext in _PRODUCT_EXT_ICONS:
        return _PRODUCT_EXT_ICONS[ext], prod.name
    icon = _SECTION_ICONS.get(section_type, "bolt")
    return icon, prod.name


def products_kb(
    products: Iterable[Product],
    section_type: str,
    back_cb: Optional[str] = None,
    direct_buy: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    cb_prefix = "buy" if direct_buy else "prod"
    styles = ("primary", "success")
    for idx, prod in enumerate(products):
        icon, label_name = _resolve_product_icon(prod, section_type)
        builder.row(
            _btn(
                f"{label_name}  •  {fmt_money(prod.price)}",
                style=styles[idx % 2],
                icon=icon,
                callback_data=f"{cb_prefix}:{prod.id}",
            )
        )
    resolved_back = back_cb or ("menu:stars_premium" if section_type == "premium" else f"sec:{section_type}")
    builder.row(
        _btn("Orqaga", style="success", icon="back", callback_data=resolved_back),
        _btn("Menyu", style="primary", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


def product_detail_kb(product_id: int, category_id: int, available: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if available:
        builder.row(_btn("Buyurtma berish", style="success", icon="bolt", callback_data=f"buy:{product_id}"))
    builder.row(
        _btn("Orqaga", style="primary", icon="back", callback_data=f"cat:{category_id}"),
        _btn("Menyu", style="success", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


def quick_target_kb(
    username: Optional[str],
    input_type: str,
    back_cb: Optional[str] = None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if input_type == "username":
        builder.row(
            _btn("O'zimga", style="success", icon="user", callback_data="quick_target:self"),
            _btn("Boshqaga", style="primary", icon="people", callback_data="quick_target:other"),
        )
    if back_cb:
        builder.row(
            _btn("Orqaga", style="primary", icon="back", callback_data=back_cb),
            _btn("Bekor qilish", style="danger", icon="cancel", callback_data="fsm_cancel:menu:home"),
        )
    else:
        builder.row(_btn("Bekor qilish", style="danger", icon="cancel", callback_data="fsm_cancel:menu:home"))
    return builder.as_markup()


def quick_quantity_kb(min_q: int, max_q: int, price_unit: int = 1) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    candidates = [100, 500, 1000, 2500, 5000, 10000] if price_unit >= 1000 else [50, 100, 250, 500, 1000, 5000]
    valid = sorted({q for q in candidates if min_q <= q <= max_q})
    row_btns = []
    for q in valid[:6]:
        row_btns.append(
            _btn(f"{q:,}".replace(",", " "), style="primary", icon="bolt", callback_data=f"quick_qty:{q}")
        )
        if len(row_btns) == 3:
            builder.row(*row_btns)
            row_btns = []
    if row_btns:
        builder.row(*row_btns)
    builder.row(_btn("Bekor qilish", style="danger", icon="cancel", callback_data="fsm_cancel:menu:home"))
    return builder.as_markup()


def order_confirm_kb(has_promo: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Tasdiqlash va To'lash", style="success", icon="ok", callback_data="ord_flow:confirm"))
    if not has_promo:
        builder.row(_btn("Promo-kod qo'llash", style="primary", icon="ticket", callback_data="ord_flow:promo"))
    builder.row(_btn("Bekor qilish", style="danger", icon="cancel", callback_data="fsm_cancel:menu:home"))
    return builder.as_markup()


def order_payment_methods_kb(
    order_id: int,
    can_pay_balance: bool,
    click_enabled: bool = False,
    payme_enabled: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if can_pay_balance:
        builder.row(
            _btn("Ichki balansdan to'lash", style="success", icon="money", callback_data=f"pay_ord:balance:{order_id}")
        )
    builder.row(
        _btn("HUMO | Asosiy Karta", style="primary", icon="bolt", callback_data=f"pay_ord:manual:{order_id}"),
    )
    extra_row = []
    if click_enabled:
        extra_row.append(_btn("Click", style="primary", icon="bolt", callback_data=f"pay_ord:click:{order_id}"))
    if payme_enabled:
        extra_row.append(_btn("Payme", style="primary", icon="diamond", callback_data=f"pay_ord:payme:{order_id}"))
    if extra_row:
        builder.row(*extra_row)
    builder.row(
        _btn("Bekor qilish", style="danger", icon="cancel", callback_data=f"ord_cancel:{order_id}"),
        _btn("Menyu", style="success", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


def profile_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _btn("Hisob to'ldirish", style="success", icon="money", callback_data="bal:topup"),
        _btn("Tranzaksiyalar", style="primary", icon="history", callback_data="bal:history"),
    )
    builder.row(
        _btn("Buyurtmalarim", style="primary", icon="rocket", callback_data="menu:orders:0"),
        _btn("Orqaga", style="success", icon="back", callback_data="menu:home"),
    )
    return builder.as_markup()


def balance_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Hisob to'ldirish", style="success", icon="money", callback_data="bal:topup"))
    builder.row(
        _btn("Tranzaksiyalar", style="primary", icon="history", callback_data="bal:history"),
        _btn("Profil", style="primary", icon="user", callback_data="menu:profile"),
    )
    builder.row(_btn("Bosh menyu", style="success", icon="home", callback_data="menu:home"))
    return builder.as_markup()


def topup_amounts_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Summa kiritish", style="primary", icon="edit", callback_data="topup_amt:custom"))
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:profile"))
    return builder.as_markup()


def topup_methods_kb(amount: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("HUMO | Asosiy Karta", style="success", icon="money", callback_data=f"topup_pay:manual:{amount}"))
    builder.row(_btn("Orqaga", style="primary", icon="back", callback_data="bal:topup"))
    return builder.as_markup()


def payment_url_kb(url: str, back_cb: str = "menu:profile") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("To'lov sahifasiga o'tish", style="success", icon="bolt", url=url))
    builder.row(_btn("Bosh menyu", style="primary", icon="home", callback_data=back_cb))
    return builder.as_markup()


def manual_receipt_kb(payment_id: int, support_username: str = "Otabek_boy") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Chek yuborish (Tasdiqlash)", style="success", icon="ok", callback_data=f"manual_send:{payment_id}"))
    clean = support_username.lstrip("@")
    if clean:
        builder.row(
            _btn(f"Admin: @{clean}", style="primary", icon="crown", url=f"https://t.me/{clean}"),
            _btn("Menyu", style="success", icon="home", callback_data="menu:home"),
        )
    else:
        builder.row(_btn("Bosh menyu", style="success", icon="home", callback_data="menu:home"))
    return builder.as_markup()


def orders_list_kb(orders: List[Order], page: int, has_next: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for o in orders:
        pname = o.product.name[:22] if o.product else f"#{o.product_id}"
        builder.row(
            _btn(
                f"{o.order_code}  •  {o.status}  •  {pname}",
                style="primary",
                icon="rocket",
                callback_data=f"ord_view:{o.id}",
            )
        )
    nav: List[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_btn("Oldingi", style="primary", icon="back", callback_data=f"menu:orders:{page - 1}"))
    if has_next:
        nav.append(_btn("Keyingi", style="primary", icon="bolt", callback_data=f"menu:orders:{page + 1}"))
    if nav:
        builder.row(*nav)
    builder.row(_btn("Bosh menyu", style="success", icon="home", callback_data="menu:home"))
    return builder.as_markup()


def order_detail_kb(order: Order) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if order.status == "Pending":
        builder.row(_btn("Hozir to'lash", style="success", icon="money", callback_data=f"ord_paymenu:{order.id}"))
    if order.external_order_id and order.status in {"Paid", "Processing"}:
        builder.row(_btn("Holatni yangilash", style="primary", icon="refresh", callback_data=f"ord_sync:{order.id}"))
    if order.status == "Pending" or (order.status == "Paid" and not order.external_order_id):
        builder.row(_btn("Buyurtmani bekor qilish", style="danger", icon="cancel", callback_data=f"ord_cancel:{order.id}"))
    builder.row(
        _btn("Buyurtmalar", style="primary", icon="back", callback_data="menu:orders:0"),
        _btn("Menyu", style="success", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


def promo_menu_kb(channel_url: str = "https://t.me/smm_boy") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Promo-kodni kiritish", style="success", icon="ticket", callback_data="promo:enter"))
    builder.row(_btn("Promo-kodni olish", style="primary", icon="gift", url=channel_url))
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:home"))
    return builder.as_markup()


def promo_input_kb(channel_url: str = "https://t.me/smm_boy") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Promo-kodni olish", style="primary", icon="gift", url=channel_url))
    builder.row(_btn("Bekor qilish", style="danger", icon="cancel", callback_data="fsm_cancel:menu:home"))
    return builder.as_markup()


def referral_menu_kb(share_url: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_btn("Do'stlarga ulashish", style="success", icon="share", url=share_url))
    builder.row(_btn("Orqaga", style="primary", icon="back", callback_data="menu:home"))
    return builder.as_markup()


def support_menu_kb(
    support_username: str,
    news_url: str = "https://t.me/smm_boy",
    group_url: str = "https://t.me/smm_boy_group",
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    clean = support_username.lstrip("@")
    if clean:
        builder.row(_btn("Adminga yozish", style="primary", icon="crown", url=f"https://t.me/{clean}"))
    builder.row(
        _btn("News Channel", style="primary", icon="tg", url=news_url),
        _btn("Muhokama guruhi", style="primary", icon="chat", url=group_url),
    )
    builder.row(_btn("Bot orqali murojaat", style="success", icon="note", callback_data="support:ticket"))
    builder.row(_btn("Orqaga", style="success", icon="back", callback_data="menu:home"))
    return builder.as_markup()


def force_sub_kb(channels: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        builder.row(_btn(ch.title, style="primary", icon="tg", url=ch.invite_url))
    builder.row(_btn("Obunani tekshirish", style="success", icon="ok", callback_data="sub:check"))
    return builder.as_markup()
