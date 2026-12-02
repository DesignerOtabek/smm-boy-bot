from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import Settings
from database.models import Admin, Order, Payment, Product, ProviderConfig, Setting, User
from providers.registry import build_provider_client


async def is_user_admin(session: AsyncSession, settings: Settings, telegram_id: int) -> bool:
    if telegram_id in settings.admin_ids:
        return True
    admin = await session.scalar(
        select(Admin).where(Admin.telegram_id == telegram_id, Admin.is_active.is_(True))
    )
    return admin is not None


async def get_dashboard_stats(session: AsyncSession) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(hours=24)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_users = await session.scalar(select(func.count(User.id))) or 0
    active_users_24h = (
        await session.scalar(select(func.count(User.id)).where(User.last_active_at >= day_ago))
    ) or 0
    today_users = (
        await session.scalar(select(func.count(User.id)).where(User.created_at >= today_start))
    ) or 0
    total_user_balances = (
        await session.scalar(select(func.coalesce(func.sum(User.balance), 0)))
    ) or Decimal("0.00")

    total_orders = await session.scalar(select(func.count(Order.id))) or 0
    today_orders = (
        await session.scalar(select(func.count(Order.id)).where(Order.created_at >= today_start))
    ) or 0
    pending_orders = (
        await session.scalar(
            select(func.count(Order.id)).where(Order.status.in_(["Pending", "Paid", "Processing"]))
        )
    ) or 0
    completed_orders = (
        await session.scalar(select(func.count(Order.id)).where(Order.status == "Completed"))
    ) or 0
    total_revenue = (
        await session.scalar(
            select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                Order.status.in_(["Paid", "Processing", "Completed"])
            )
        )
    ) or Decimal("0.00")
    today_revenue = (
        await session.scalar(
            select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                Order.created_at >= today_start,
                Order.status.in_(["Paid", "Processing", "Completed"]),
            )
        )
    ) or Decimal("0.00")
    pending_manual_payments = (
        await session.scalar(
            select(func.count(Payment.id)).where(
                Payment.method == "manual",
                Payment.status == "AwaitingVerification",
            )
        )
    ) or 0

    return {
        "total_users": int(total_users),
        "active_users_24h": int(active_users_24h),
        "today_users": int(today_users),
        "total_user_balances": Decimal(str(total_user_balances)),
        "total_orders": int(total_orders),
        "today_orders": int(today_orders),
        "pending_orders": int(pending_orders),
        "completed_orders": int(completed_orders),
        "total_revenue": Decimal(str(total_revenue)),
        "today_revenue": Decimal(str(today_revenue)),
        "pending_manual_payments": int(pending_manual_payments),
    }


async def bulk_adjust_prices_percent(
    session: AsyncSession,
    percent: Decimal,
    section_filter: Optional[str] = None,
) -> int:
    """Increase or decrease active product prices by percentage (e.g. +10 or -5)."""
    from database.models import Category

    stmt = (
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .where(Product.is_active.is_(True), Category.is_active.is_(True))
    )
    if section_filter:
        stmt = stmt.where(Category.section_type == section_filter)
    prods = list((await session.scalars(stmt)).all())
    multiplier = Decimal("1") + (Decimal(percent) / Decimal("100"))
    if multiplier <= Decimal("0"):
        return 0
    count = 0
    for p in prods:
        new_p = (Decimal(p.price) * multiplier).quantize(Decimal("0.01"))
        if new_p < Decimal("100"):
            new_p = Decimal("100.00")
        p.price = new_p
        count += 1
    await session.flush()
    return count


async def list_admins(session: AsyncSession) -> List[Admin]:
    return list((await session.scalars(select(Admin).order_by(Admin.id))).all())


async def add_admin_user(
    session: AsyncSession,
    telegram_id: int,
    username: Optional[str] = None,
    added_by: Optional[int] = None,
) -> Admin:
    existing = await session.scalar(select(Admin).where(Admin.telegram_id == telegram_id))
    if existing:
        existing.is_active = True
        if username:
            existing.username = username.lstrip("@")
        await session.flush()
        return existing
    adm = Admin(
        telegram_id=telegram_id,
        username=username.lstrip("@") if username else None,
        role="admin",
        is_active=True,
        added_by=added_by,
    )
    session.add(adm)
    await session.flush()
    return adm


async def remove_admin_user(session: AsyncSession, admin_id: int) -> bool:
    adm = await session.get(Admin, admin_id)
    if not adm or adm.role == "superadmin":
        return False
    await session.delete(adm)
    await session.flush()
    return True


async def find_user(session: AsyncSession, query: str) -> Optional[User]:
    q = (query or "").strip()
    if q.isdigit():
        return await session.scalar(select(User).where(User.telegram_id == int(q)))
    clean_uname = q.lstrip("@")
    return await session.scalar(select(User).where(func.lower(User.username) == clean_uname.lower()))


async def list_recent_users(session: AsyncSession, limit: int = 15) -> List[User]:
    stmt = select(User).order_by(desc(User.created_at)).limit(limit)
    return list((await session.scalars(stmt)).all())


async def list_orders_for_admin(
    session: AsyncSession,
    status_filter: Optional[str] = None,
    limit: int = 15,
) -> List[Order]:
    stmt = select(Order).options(selectinload(Order.product), selectinload(Order.user))
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    stmt = stmt.order_by(desc(Order.created_at)).limit(limit)
    return list((await session.scalars(stmt)).all())


async def get_all_active_user_ids(session: AsyncSession) -> List[int]:
    stmt = select(User.telegram_id).where(User.is_blocked.is_(False), User.is_active.is_(True))
    return list((await session.scalars(stmt)).all())


async def get_setting_value(session: AsyncSession, key: str, default: str = "") -> str:
    row = await session.get(Setting, key)
    return row.value if row else default


async def set_setting_value(session: AsyncSession, key: str, value: str, description: str = "") -> Setting:
    row = await session.get(Setting, key)
    if row:
        row.value = str(value)
        if description:
            row.description = description
    else:
        row = Setting(key=key, value=str(value), description=description or key)
        session.add(row)
    await session.flush()
    return row


async def list_providers(session: AsyncSession) -> List[ProviderConfig]:
    return list((await session.scalars(select(ProviderConfig).order_by(ProviderConfig.id))).all())


async def get_provider(session: AsyncSession, provider_id: int) -> Optional[ProviderConfig]:
    return await session.get(ProviderConfig, provider_id)


async def update_provider_credentials(
    session: AsyncSession,
    provider_id: int,
    api_url: str,
    api_key: str,
    is_active: bool = True,
) -> Optional[ProviderConfig]:
    prov = await session.get(ProviderConfig, provider_id)
    if not prov:
        return None
    prov.api_url = api_url.strip().rstrip("/")
    prov.api_key = api_key.strip()
    prov.is_active = bool(is_active and prov.api_url and prov.api_key)
    prov.last_status = "configured" if prov.is_active else "unconfigured"
    await session.flush()
    return prov


async def check_provider_health(session: AsyncSession, provider_id: int) -> Tuple[bool, str]:
    prov = await session.get(ProviderConfig, provider_id)
    if not prov:
        return False, "Provayder topilmadi."
    client = build_provider_client(prov)
    res = await client.health_check()
    prov.last_checked_at = datetime.now(timezone.utc)
    prov.last_status = res.provider_status
    await session.flush()
    return res.success, res.message
