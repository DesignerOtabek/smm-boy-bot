from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from config import Settings
from database.models import Order, Product
from services.notification_service import NotificationService
from services.order_service import sync_order_with_provider

logger = logging.getLogger(__name__)


async def sync_all_processing_orders(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    notifier: NotificationService,
    limit: int = 30,
) -> int:
    """
    Poll live status of all active API-backed Processing orders.
    Automatically marks Completed or auto-refunds Cancelled/Refunded orders and notifies users.
    Returns count of checked orders.
    """
    checked = 0
    async with session_factory() as session:
        stmt = (
            select(Order)
            .options(selectinload(Order.product).selectinload(Product.provider))
            .where(
                Order.status == "Processing",
                Order.external_order_id.is_not(None),
            )
            .limit(limit)
        )
        orders = list((await session.scalars(stmt)).all())
        for order in orders:
            try:
                await sync_order_with_provider(session, order, notifier=notifier)
                checked += 1
            except Exception as exc:
                logger.warning("Auto-sync failed for order %s: %s", order.order_code, exc)
        if checked:
            await session.commit()
    return checked


async def auto_order_sync_loop(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    notifier: NotificationService,
    interval_seconds: int = 45,
) -> None:
    """Background loop keeping API orders automatically synchronized."""
    logger.info("Auto order sync background worker started (interval=%ss)", interval_seconds)
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            await sync_all_processing_orders(session_factory, settings, notifier)
        except asyncio.CancelledError:
            logger.info("Auto order sync worker stopped.")
            raise
        except Exception as exc:
            logger.exception("Error in auto_order_sync_loop: %s", exc)
