from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Referral, Transaction, User
from utils.security import generate_referral_code


async def get_or_create_user(
    session: AsyncSession,
    telegram_id: int,
    username: Optional[str],
    full_name: str,
) -> Tuple[User, bool]:
    """Fetch existing user or register a new one using ONLY Telegram ID & username (no phone)."""
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    now = datetime.now(timezone.utc)
    clean_username = username.lstrip("@") if username else None
    clean_name = (full_name or "").strip()[:128] or (clean_username or f"User_{telegram_id}")

    if user:
        changed = False
        if user.username != clean_username:
            user.username = clean_username
            changed = True
        if user.full_name != clean_name:
            user.full_name = clean_name
            changed = True
        user.last_active_at = now
        user.is_active = True
        if changed:
            await session.flush()
        return user, False

    ref_code = generate_referral_code(telegram_id)
    while await session.scalar(select(User.id).where(User.referral_code == ref_code)):
        ref_code = generate_referral_code(telegram_id)

    user = User(
        telegram_id=telegram_id,
        username=clean_username,
        full_name=clean_name,
        balance=Decimal("0.00"),
        referral_code=ref_code,
        last_active_at=now,
    )
    session.add(user)
    await session.flush()
    return user, True


async def get_user_by_telegram_id(session: AsyncSession, telegram_id: int) -> Optional[User]:
    return await session.scalar(select(User).where(User.telegram_id == telegram_id))


async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
    return await session.get(User, user_id)


async def get_user_referral_count(session: AsyncSession, user_id: int) -> int:
    count = await session.scalar(select(func.count(Referral.id)).where(Referral.referrer_id == user_id))
    return int(count or 0)


async def adjust_user_balance(
    session: AsyncSession,
    user: User,
    delta: Decimal,
    tx_type: str,
    description: str,
    order_id: Optional[int] = None,
    payment_id: Optional[int] = None,
) -> Transaction:
    """Atomically adjust user balance and record an immutable Transaction ledger entry."""
    delta = Decimal(delta).quantize(Decimal("0.01"))
    before = Decimal(user.balance).quantize(Decimal("0.01"))
    after = before + delta
    if after < Decimal("0.00"):
        raise ValueError("Balans manfiy bo'lishi mumkin emas.")

    user.balance = after
    tx = Transaction(
        user_id=user.id,
        order_id=order_id,
        payment_id=payment_id,
        tx_type=tx_type,
        amount=delta,
        balance_before=before,
        balance_after=after,
        description=description[:255],
    )
    session.add(tx)
    await session.flush()
    return tx


async def list_user_transactions(session: AsyncSession, user_id: int, limit: int = 10) -> List[Transaction]:
    stmt = (
        select(Transaction)
        .where(Transaction.user_id == user_id)
        .order_by(desc(Transaction.created_at), desc(Transaction.id))
        .limit(limit)
    )
    return list((await session.scalars(stmt)).all())
