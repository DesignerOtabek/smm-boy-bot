from __future__ import annotations

from typing import List, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.models import Admin, Category, Order, Payment, Product, PromoCode, ProviderConfig, RequiredChannel
from utils.formatting import CUSTOM_EMOJI_IDS


def _abtn(
    text: str,
    style: Optional[str] = None,
    icon: Optional[str] = None,
    **kwargs,
) -> InlineKeyboardButton:
    extra: dict[str, str] = {}
    if style:
        extra["style"] = style
    if icon:
        extra["icon_custom_emoji_id"] = CUSTOM_EMOJI_IDS.get(icon, icon)
    return InlineKeyboardButton(text=text, **extra, **kwargs)


def admin_home_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("Dashboard", style="primary", icon="stats", callback_data="admin:dashboard"),
        _abtn("Narxlar (Tezkor)", style="success", icon="money", callback_data="admin:prices"),
    )
    builder.row(
        _abtn("Buyurtmalar", style="primary", icon="rocket", callback_data="admin:orders:all"),
        _abtn("Cheklar", style="success", icon="note", callback_data="admin:payments"),
    )
    builder.row(
        _abtn("Mijozlar", style="primary", icon="people", callback_data="admin:users"),
        _abtn("Promo-kodlar", style="success", icon="ticket", callback_data="admin:promos"),
    )
    builder.row(
        _abtn("Kategoriyalar", style="primary", icon="folders", callback_data="admin:cats"),
        _abtn("Mahsulotlar", style="primary", icon="gift", callback_data="admin:prods"),
    )
    builder.row(
        _abtn("Majburiy obuna", style="primary", icon="lock", callback_data="admin:subs"),
        _abtn("Referal", style="success", icon="handshake", callback_data="admin:referrals"),
    )
    builder.row(
        _abtn("API Provayder", style="primary", icon="key", callback_data="admin:providers"),
        _abtn("Broadcast", style="success", icon="broadcast", callback_data="admin:broadcast"),
    )
    builder.row(
        _abtn("Adminlar", style="primary", icon="crown", callback_data="admin:admins"),
        _abtn("Sozlamalar", style="primary", icon="briefcase", callback_data="admin:settings"),
    )
    builder.row(
        _abtn("Bosh menyu", style="success", icon="home", callback_data="menu:home"),
    )
    return builder.as_markup()


def admin_back_kb(target: str = "admin:home") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Admin Panel", style="primary", icon="back", callback_data=target))
    return builder.as_markup()


def admin_users_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("ID / Username orqali qidirish", style="primary", icon="search", callback_data="admin:user_search"))
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_user_actions_kb(target_user_id: int, is_blocked: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("Balans qo'shish", style="success", icon="plus", callback_data=f"admin:ubal_add:{target_user_id}"),
        _abtn("Balans yechish", style="danger", icon="minus", callback_data=f"admin:ubal_sub:{target_user_id}"),
    )
    block_label = "Blokdan chiqarish" if is_blocked else "Bloklash"
    block_icon = "ok" if is_blocked else "cancel"
    block_style = "success" if is_blocked else "danger"
    builder.row(_abtn(block_label, style=block_style, icon=block_icon, callback_data=f"admin:utoggle_block:{target_user_id}"))
    builder.row(_abtn("Foydalanuvchilar", style="primary", icon="back", callback_data="admin:users"))
    return builder.as_markup()


def admin_orders_filter_kb(orders: List[Order]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("ID bo'yicha qidirish", style="primary", icon="search", callback_data="admin:ord_search"),
    )
    builder.row(
        _abtn("Hammasi", style="primary", callback_data="admin:orders:all"),
        _abtn("Processing", style="primary", icon="bolt", callback_data="admin:orders:Processing"),
        _abtn("Completed", style="success", icon="ok", callback_data="admin:orders:Completed"),
    )
    for o in orders[:10]:
        builder.row(
            _abtn(
                f"{o.order_code}  •  {o.status}  •  {o.total_amount:,.0f}",
                style="primary",
                icon="rocket",
                callback_data=f"admin:ord:{o.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_order_actions_kb(order: Order) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Processing", style="primary", icon_custom_emoji_id="5431449001532594346", callback_data=f"admin:ord_set:{order.id}:Processing"),
        InlineKeyboardButton(text="Completed", style="success", icon_custom_emoji_id="5427009714745517609", callback_data=f"admin:ord_set:{order.id}:Completed"),
    )
    builder.row(
        InlineKeyboardButton(text="🔄 Refund (Qaytarish)", style="primary", callback_data=f"admin:ord_set:{order.id}:Refunded"),
        InlineKeyboardButton(text="Cancelled", style="danger", icon_custom_emoji_id="5465665476971471368", callback_data=f"admin:ord_set:{order.id}:Cancelled"),
    )
    builder.row(InlineKeyboardButton(text="⬅️ Buyurtmalar", callback_data="admin:orders:all"))
    return builder.as_markup()


def admin_manual_payments_kb(payments: List[Payment]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for p in payments:
        builder.row(
            _abtn(
                f"{p.payment_code} | {p.amount:,.0f} so'm",
                style="primary",
                icon="note",
                callback_data=f"admin:pay_view:{p.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_payment_verify_kb(payment_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("Tasdiqlash", style="success", icon="ok", callback_data=f"admin:pay_ok:{payment_id}"),
        _abtn("Rad etish", style="danger", icon="cancel", callback_data=f"admin:pay_no:{payment_id}"),
    )
    builder.row(_abtn("To'lovlar ro'yxati", style="primary", icon="back", callback_data="admin:payments"))
    return builder.as_markup()


def admin_categories_kb(cats: List[Category]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Yangi kategoriya qo'shish", style="success", icon="plus", callback_data="admin:cat_add"))
    for c in cats:
        state = "🟢" if c.is_active else "🔴"
        builder.row(
            _abtn(
                f"{state} {c.icon} {c.name} [{c.section_type}]",
                style="primary" if c.is_active else "danger",
                callback_data=f"admin:cat_toggle:{c.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_product_categories_kb(cats: List[Category]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Yangi mahsulot qo'shish", style="success", icon="plus", callback_data="admin:prod_add"))
    styles = ("primary", "success")
    for idx, c in enumerate(cats):
        builder.row(
            _abtn(
                f"{c.icon} {c.name}",
                style=styles[idx % 2],
                callback_data=f"admin:prods_cat:{c.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="primary", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_products_kb(prods: List[Product], category_id: int | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Yangi mahsulot qo'shish", style="success", icon="plus", callback_data="admin:prod_add"))
    for p in prods:
        state = "🟢" if p.is_active else "🔴"
        mode = "👨‍💻" if p.delivery_type == "manual" else "⚡"
        builder.row(
            _abtn(
                f"{state}{mode} {p.name[:24]} ({p.price:,.0f})",
                style="primary" if p.is_active else "danger",
                callback_data=f"admin:prod_view:{p.id}",
            )
        )
    if category_id is not None:
        builder.row(_abtn("Kategoriyalar", style="primary", icon="back", callback_data="admin:prods"))
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_product_actions_kb(prod: Product) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("Narxni o'zgartirish", style="primary", icon="money", callback_data=f"admin:prod_price:{prod.id}"),
        _abtn("Nomini o'zgartirish", style="primary", icon="edit", callback_data=f"admin:prod_name:{prod.id}"),
    )
    builder.row(
        _abtn("Min / Max miqdor", style="primary", icon="bolt", callback_data=f"admin:prod_qty:{prod.id}"),
        _abtn(
            f"Turi: {prod.delivery_type.upper()}",
            style="primary",
            icon="rocket",
            callback_data=f"admin:prod_mode:{prod.id}",
        ),
    )
    builder.row(
        _abtn(
            "O'chirish" if prod.is_active else "Yoqish",
            style="danger" if prod.is_active else "success",
            icon="cancel" if prod.is_active else "ok",
            callback_data=f"admin:prod_toggle:{prod.id}",
        ),
    )
    builder.row(
        _abtn("Mahsulotlar", style="primary", icon="back", callback_data=f"admin:prods_cat:{prod.category_id}"),
        _abtn("Admin", style="success", icon="crown", callback_data="admin:home"),
    )
    return builder.as_markup()


def admin_promos_kb(promos: List[PromoCode]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Yangi promo-kod yaratish", style="success", icon="plus", callback_data="admin:promo_add"))
    for pr in promos[:10]:
        state = "🟢" if pr.is_active else "🔴"
        builder.row(
            _abtn(
                f"{state} {pr.code} ({pr.used_count}/{pr.max_uses})",
                style="primary" if pr.is_active else "danger",
                icon="ticket",
                callback_data=f"admin:promo_toggle:{pr.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_providers_kb(providers: List[ProviderConfig]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for p in providers:
        state = "🟢" if p.is_active else "🔴"
        builder.row(
            _abtn(
                f"{state} {p.name} ({p.last_status})",
                style="primary" if p.is_active else "danger",
                icon="key",
                callback_data=f"admin:prov_view:{p.id}",
            )
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_provider_actions_kb(provider_id: int, provider_type: str = "") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("URL & API Key sozlash", style="primary", icon="key", callback_data=f"admin:prov_edit:{provider_id}"),
        _abtn("Tekshirish", style="success", icon="ok", callback_data=f"admin:prov_test:{provider_id}"),
    )
    if provider_type == "smm":
        builder.row(
            _abtn(
                "SMM xizmatlarni avto-import qilish",
                style="success",
                icon="rocket",
                callback_data=f"admin:prov_import:{provider_id}",
            )
        )
    builder.row(_abtn("Provayderlar", style="primary", icon="back", callback_data="admin:providers"))
    return builder.as_markup()


def admin_settings_kb(maintenance_mode: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    m_text = "Texnik rejim: YOQILGAN" if maintenance_mode else "Texnik rejim: O'CHIQ"
    builder.row(_abtn(m_text, style="danger" if maintenance_mode else "success", icon="warn" if maintenance_mode else "ok", callback_data="admin:set_toggle_maint"))
    builder.row(
        _abtn("Referal bonusi", style="primary", icon="handshake", callback_data="admin:set_edit:referral_bonus_uzs"),
        _abtn("Karta raqami", style="primary", icon="money", callback_data="admin:set_edit:manual_payment_card"),
    )
    builder.row(
        _abtn("Stars kursi", style="primary", icon="star", callback_data="admin:set_edit:stars_to_uzs_rate"),
        _abtn("Support username", style="primary", icon="crown", callback_data="admin:set_edit:support_username"),
    )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_subs_kb(channels: List[RequiredChannel], enabled: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    mode_text = "Majburiy obuna: YOQILGAN" if enabled else "Majburiy obuna: O'CHIQ"
    builder.row(_abtn(mode_text, style="success" if enabled else "danger", icon="lock" if enabled else "warn", callback_data="admin:sub_toggle_mode"))
    builder.row(_abtn("Kanal / Guruh qo'shish", style="primary", icon="plus", callback_data="admin:sub_add"))
    for ch in channels:
        state = "🟢" if ch.is_active else "🔴"
        builder.row(
            _abtn(f"{state} {ch.title}", style="primary", callback_data=f"admin:sub_toggle:{ch.id}"),
            _abtn("O'chirish", style="danger", icon="trash", callback_data=f"admin:sub_del:{ch.id}"),
        )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_prices_hub_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        _abtn("Stars narxi (1 dona)", style="primary", icon="star", callback_data="admin:price_stars"),
        _abtn("Premium narxlari", style="primary", icon="diamond", callback_data="admin:price_sec:premium"),
    )
    builder.row(
        _abtn("Oddiy giftlar narxi", style="success", icon="gift", callback_data="admin:price_sec:gifts"),
        _abtn("Telegram SMM", style="primary", icon="tg", callback_data="admin:price_sec:smm_tg"),
    )
    builder.row(
        _abtn("Instagram SMM", style="primary", icon="ig", callback_data="admin:price_sec:smm_ig"),
        _abtn("TikTok SMM", style="success", icon="tt", callback_data="admin:price_sec:smm_tt"),
    )
    builder.row(
        _abtn("Uzbek SMM", style="success", icon="uz", callback_data="admin:price_sec:smm_uz"),
        _abtn("Barcha narxlar (%)", style="primary", icon="bolt", callback_data="admin:price_bulk"),
    )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()


def admin_price_categories_kb(cats: List[Category]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    styles = ("primary", "success")
    for idx, c in enumerate(cats):
        builder.row(_abtn(f"{c.icon} {c.name}", style=styles[idx % 2], callback_data=f"admin:price_cat:{c.id}"))
    builder.row(_abtn("Narxlar menyusi", style="primary", icon="back", callback_data="admin:prices"))
    return builder.as_markup()


def admin_price_products_kb(prods: List[Product]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    styles = ("primary", "success")
    for idx, p in enumerate(prods):
        builder.row(
            _abtn(
                f"{p.name[:24]}  •  {p.price:,.0f} so'm",
                style=styles[idx % 2],
                icon="money",
                callback_data=f"admin:price_set:{p.id}",
            )
        )
    builder.row(_abtn("Narxlar menyusi", style="primary", icon="back", callback_data="admin:prices"))
    return builder.as_markup()


def admin_admins_kb(admins: List[Admin]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_abtn("Yangi admin qo'shish", style="success", icon="plus", callback_data="admin:admin_add"))
    for a in admins:
        label = f"{a.telegram_id}" + (f" (@{a.username})" if a.username else "")
        if a.role == "superadmin":
            builder.row(_abtn(label, style="primary", icon="crown", callback_data="admin:admins"))
        else:
            builder.row(
                _abtn(label, style="primary", icon="key", callback_data="admin:admins"),
                _abtn("O'chirish", style="danger", icon="trash", callback_data=f"admin:admin_del:{a.id}"),
            )
    builder.row(_abtn("Admin Panel", style="success", icon="back", callback_data="admin:home"))
    return builder.as_markup()
