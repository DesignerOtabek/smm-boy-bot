from __future__ import annotations

import asyncio
import logging
from decimal import Decimal
from typing import Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import Category, Product, ProviderConfig, Setting
from providers.fragment_provider import fetch_fragment_market_items

logger = logging.getLogger(__name__)


async def _get_ton_uzs_rate(session: AsyncSession) -> Decimal:
    row = await session.get(Setting, "ton_to_uzs_rate")
    if row and row.value:
        try:
            val = Decimal(row.value)
            if val > 0:
                return val
        except Exception:
            pass
    return Decimal("36000")


async def sync_fragment_nft_catalog(session: AsyncSession) -> Tuple[int, int, str]:
    """
    Pull real live NFT Gifts, Usernames, and +888 Numbers from fragment.com
    and update the NFT Market categories in the database.
    Returns (gifts_count, total_items, status_message).
    """
    ton_rate = await _get_ton_uzs_rate(session)
    tg_prov = await session.scalar(
        select(ProviderConfig).where(ProviderConfig.provider_type == "telegram_goods")
    )

    gifts_items = await fetch_fragment_market_items("gifts", limit=6)
    username_items = await fetch_fragment_market_items("usernames", limit=5)
    number_items = await fetch_fragment_market_items("numbers", limit=5)

    mapping = [
        ("nft-fragment-gifts", "💎 Fragment NFT Gifts (Jonli)", "🎁", gifts_items),
        ("nft-fragment-usernames", "👤 Fragment Usernames (Jonli)", "👤", username_items),
        ("nft-fragment-numbers", "📱 +888 Virtual Raqamlar (Jonli)", "📱", number_items),
    ]

    total_synced = 0
    for slug, cat_name, icon, items in mapping:
        if not items:
            continue
        cat = await session.scalar(select(Category).where(Category.slug == slug))
        if not cat:
            cat = Category(
                slug=slug,
                section_type="nft",
                name=cat_name,
                icon=icon,
                description="Fragment.com dan avtomatik yangilanadigan jonli bozor",
                sort_order=1,
                is_active=True,
            )
            session.add(cat)
            await session.flush()

        # Deactivate old synced items in this live category before inserting fresh ones
        old_prods = (
            await session.scalars(select(Product).where(Product.category_id == cat.id))
        ).all()
        old_by_ext = {p.external_service_id: p for p in old_prods if p.external_service_id}
        for p in old_prods:
            if p.external_service_id and p.external_service_id.startswith("frag_live:"):
                p.is_active = False

        for idx, item in enumerate(items, start=1):
            ext_id = f"frag_live:{item.url}"
            uzs_price = (item.ton_price * ton_rate).quantize(Decimal("100"))
            label_title = f"{icon} {item.title} ({item.ton_price:,.0f} TON)".replace(",", " ")
            desc = (
                f"Fragment jonli narxi: {item.ton_price:,.2f} TON (≈ {uzs_price:,.0f} so'm)\n"
                f"Holat: {item.status}\n"
                f"Fragment havola: {item.url}"
            )
            existing = old_by_ext.get(ext_id)
            if existing:
                existing.name = label_title[:160]
                existing.description = desc
                existing.price = uzs_price
                existing.is_active = True
                existing.sort_order = idx
            else:
                session.add(
                    Product(
                        category_id=cat.id,
                        provider_id=tg_prov.id if tg_prov else None,
                        name=label_title[:160],
                        description=desc,
                        price=uzs_price,
                        price_unit=1,
                        min_quantity=1,
                        max_quantity=1,
                        input_label="Qabul qiluvchi @username yoki TON hamyon manzili",
                        input_placeholder="@username",
                        input_type="text",
                        delivery_type="api" if (tg_prov and tg_prov.is_active) else "manual",
                        external_service_id=ext_id,
                        sort_order=idx,
                        is_active=True,
                    )
                )
            total_synced += 1

    await session.flush()
    if total_synced == 0:
        return 0, 0, "⚠️ Fragment.com dan hozircha yangi ro'yxat olib bo'lmadi."
    return (
        len(gifts_items),
        total_synced,
        f"✅ Fragment.com dan {total_synced} ta jonli NFT/Username/Raqam yangilandi!",
    )


async def auto_fragment_sync_loop(
    session_factory: async_sessionmaker[AsyncSession],
    interval_seconds: int = 600,
) -> None:
    """Keep Fragment NFT Market automatically refreshed in the background."""
    logger.info("Fragment NFT Market auto-sync loop started (interval=%ss)", interval_seconds)
    # Initial sync right on startup
    try:
        async with session_factory() as session:
            _, count, _ = await sync_fragment_nft_catalog(session)
            await session.commit()
            logger.info("Initial Fragment NFT Market sync complete: %s items", count)
    except Exception as exc:
        logger.warning("Initial Fragment sync error: %s", exc)

    while True:
        try:
            await asyncio.sleep(interval_seconds)
            async with session_factory() as session:
                await sync_fragment_nft_catalog(session)
                await session.commit()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Periodic Fragment sync error: %s", exc)
