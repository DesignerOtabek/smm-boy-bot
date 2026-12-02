from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models import Category, Product, ProviderConfig
from providers.registry import build_provider_client


async def list_categories_by_section(
    session: AsyncSession,
    section_type: str,
    active_only: bool = True,
) -> List[Category]:
    stmt = select(Category).where(Category.section_type == section_type)
    if active_only:
        stmt = stmt.where(Category.is_active.is_(True))
    stmt = stmt.order_by(asc(Category.sort_order), asc(Category.id))
    return list((await session.scalars(stmt)).all())


async def list_all_categories(session: AsyncSession, active_only: bool = False) -> List[Category]:
    stmt = select(Category)
    if active_only:
        stmt = stmt.where(Category.is_active.is_(True))
    stmt = stmt.order_by(asc(Category.sort_order), asc(Category.id))
    return list((await session.scalars(stmt)).all())


async def get_category(session: AsyncSession, category_id: int) -> Optional[Category]:
    return await session.get(Category, category_id)


async def list_products_by_category(
    session: AsyncSession,
    category_id: int,
    active_only: bool = True,
) -> List[Product]:
    stmt = (
        select(Product)
        .options(selectinload(Product.provider), selectinload(Product.category))
        .where(Product.category_id == category_id)
    )
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    stmt = stmt.order_by(asc(Product.sort_order), asc(Product.id))
    return list((await session.scalars(stmt)).all())


async def get_product(session: AsyncSession, product_id: int) -> Optional[Product]:
    stmt = (
        select(Product)
        .options(selectinload(Product.provider), selectinload(Product.category))
        .where(Product.id == product_id)
    )
    return await session.scalar(stmt)


async def create_category(
    session: AsyncSession,
    section_type: str,
    name: str,
    icon: str = "💠",
    description: str = "",
) -> Category:
    slug = f"{section_type}-{name.lower().replace(' ', '-')[:40]}"
    existing = await session.scalar(select(Category).where(Category.slug == slug))
    if existing:
        import secrets
        slug = f"{slug}-{secrets.token_hex(2)}"
    cat = Category(
        slug=slug,
        section_type=section_type,
        name=name.strip(),
        icon=icon.strip() or "💠",
        description=description.strip(),
        is_active=True,
    )
    session.add(cat)
    await session.flush()
    return cat


async def create_product(
    session: AsyncSession,
    category_id: int,
    name: str,
    price: Decimal,
    description: str = "",
    min_quantity: int = 1,
    max_quantity: int = 10000,
    price_unit: int = 1,
    input_label: str = "Telegram username (@username)",
    input_type: str = "text",
    delivery_type: str = "manual",
) -> Product:
    product = Product(
        category_id=category_id,
        name=name.strip(),
        description=description.strip(),
        price=Decimal(price).quantize(Decimal("0.01")),
        price_unit=max(1, price_unit),
        min_quantity=max(1, min_quantity),
        max_quantity=max(min_quantity, max_quantity),
        input_label=input_label,
        input_type=input_type,
        delivery_type=delivery_type,
        is_active=True,
    )
    session.add(product)
    await session.flush()
    return product


async def update_product_price(session: AsyncSession, product_id: int, new_price: Decimal) -> Optional[Product]:
    product = await session.get(Product, product_id)
    if not product:
        return None
    product.price = Decimal(new_price).quantize(Decimal("0.01"))
    await session.flush()
    return product


async def toggle_product_active(session: AsyncSession, product_id: int) -> Optional[Product]:
    product = await session.get(Product, product_id)
    if not product:
        return None
    product.is_active = not product.is_active
    await session.flush()
    return product


async def toggle_category_active(session: AsyncSession, category_id: int) -> Optional[Category]:
    cat = await session.get(Category, category_id)
    if not cat:
        return None
    cat.is_active = not cat.is_active
    await session.flush()
    return cat


def _infer_smm_category_meta(raw_cat: str, service_name: str) -> tuple[str, str, str, str]:
    text = f"{raw_cat} {service_name}".lower()
    if "uzbek" in text or "o'zbek" in text or "uzb" in text:
        return "uz-smm-api", "smm_uz", "🇺🇿", "O'zbek SMM Xizmatlar (API)"
    if "telegram" in text or "tg" in text:
        return "smm-telegram-api", "smm_tg", "✈️", "Telegram SMM (API)"
    if "instagram" in text or "insta" in text or "ig" in text:
        return "smm-instagram-api", "smm_ig", "📷", "Instagram SMM (API)"
    if "tiktok" in text:
        return "smm-tiktok-api", "smm_tt", "🎵", "TikTok SMM (API)"
    return "smm-other-api", "smm_tg", "📱", "Boshqa SMM Xizmatlar (API)"


async def import_smm_services_to_catalog(
    session: AsyncSession,
    provider_id: int,
    usd_to_uzs_rate: Decimal = Decimal("12800"),
    margin_percent: Decimal = Decimal("25"),
    max_services: int = 30,
) -> tuple[bool, int, int, str]:
    """
    Fetch live services from an SMM Panel v2 API and import/update them in the catalog.
    Returns (ok, created_count, updated_count, message).
    """
    prov = await session.get(ProviderConfig, provider_id)
    if not prov or prov.provider_type != "smm":
        return False, 0, 0, "❌ SMM provayder topilmadi."

    client = build_provider_client(prov)
    if not client.is_configured:
        return False, 0, 0, "⚠️ Avval SMM API URL va API Key ni kiriting."

    services = await client.get_services()
    if not services:
        return False, 0, 0, "⚠️ Provayderdan xizmatlar ro'yxatini olib bo'lmadi (yoki ro'yxat bo'sh)."

    multiplier = Decimal("1") + (Decimal(margin_percent) / Decimal("100"))
    created_cnt = 0
    updated_cnt = 0

    for item in services[:max_services]:
        try:
            usd_rate = Decimal(str(item.rate))
        except Exception:
            continue
        if usd_rate <= 0:
            continue

        uzs_price = (usd_rate * usd_to_uzs_rate * multiplier).quantize(Decimal("100"))
        if uzs_price < Decimal("500"):
            uzs_price = Decimal("500")

        slug, sec_type, icon, cat_name = _infer_smm_category_meta(item.category, item.name)
        cat = await session.scalar(select(Category).where(Category.slug == slug))
        if not cat:
            cat = Category(
                slug=slug,
                section_type=sec_type,
                name=cat_name,
                icon=icon,
                description=f"{cat_name} (API avto-import)",
                is_active=True,
            )
            session.add(cat)
            await session.flush()

        existing = await session.scalar(
            select(Product).where(
                Product.provider_id == prov.id,
                Product.external_service_id == item.service_id,
            )
        )
        if existing:
            existing.name = item.name[:160]
            existing.price = uzs_price
            existing.min_quantity = max(1, item.min_qty)
            existing.max_quantity = max(item.min_qty, item.max_qty)
            existing.is_active = True
            updated_cnt += 1
        else:
            session.add(
                Product(
                    category_id=cat.id,
                    provider_id=prov.id,
                    name=item.name[:160],
                    description=f"API Service #{item.service_id} ({item.category}). Narx 1 000 dona uchun.",
                    price=uzs_price,
                    price_unit=1000,
                    min_quantity=max(1, item.min_qty),
                    max_quantity=max(item.min_qty, item.max_qty),
                    input_label="Havola (URL) ni kiriting",
                    input_placeholder="https://t.me/...",
                    input_type="url",
                    delivery_type="api",
                    external_service_id=item.service_id,
                    is_active=True,
                )
            )
            created_cnt += 1

    await session.flush()
    return (
        True,
        created_cnt,
        updated_cnt,
        f"✅ Import yakunlandi: {created_cnt} ta yangi qo'shildi, {updated_cnt} ta yangilandi.",
    )
