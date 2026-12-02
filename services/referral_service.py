from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from database.models import Referral, Setting, User
from services.user_service import adjust_user_balance


async def _get_decimal_setting(session: AsyncSession, key: str, default: Decimal) -> Decimal:
    row = await session.get(Setting, key)
    if row and row.value:
        try:
            return Decimal(row.value)
        except Exception:
            pass
    return default


async def register_referral(
    session: AsyncSession,
    invited_user: User,
    referral_code: str,
) -> Tuple[bool, str]:
    """
    Bind a newly registered user to a referrer with anti-fraud checks:
    - Self-referral blocked
    - Existing referral binding cannot be overwritten
    - Non-existent referral code ignored
    """
    code = (referral_code or "").strip().upper()
    if not code:
        return False, "Bo'sh referal kodi."

    if invited_user.referred_by_id is not None:
        return False, "Foydalanuvchi allaqachon referalga biriktirilgan."

    existing_ref = await session.scalar(
        select(Referral).where(Referral.referred_user_id == invited_user.id)
    )
    if existing_ref:
        return False, "Referal yozuvi allaqachon mavjud."

    referrer = await session.scalar(select(User).where(User.referral_code == code))
    if not referrer:
        return False, "Referal kodi topilmadi."

    # Anti-fraud: self-referral
    if referrer.id == invited_user.id or referrer.telegram_id == invited_user.telegram_id:
        return False, "O'z-o'zini taklif qilish taqiqlangan."

    # Anti-fraud: blocked referrer
    if referrer.is_blocked:
        return False, "Taklif qiluvchi hisobi bloklangan."

    invited_user.referred_by_id = referrer.id
    session.add(
        Referral(
            referrer_id=referrer.id,
            referred_user_id=invited_user.id,
            status="pending",
            bonus_amount=Decimal("0.00"),
            fraud_flag=False,
        )
    )
    await session.flush()
    return True, "Referal muvaffaqiyatli bog'landi."


async def process_referral_reward_if_eligible(
    session: AsyncSession,
    settings: Settings,
    buyer: User,
    order_amount: Decimal,
) -> Optional[Tuple[User, Decimal]]:
    """
    Award referral bonus to the referrer when the invited user pays their first qualifying order.
    Anti-fraud:
    - Only pays once per referred user (status == 'pending')
    - Order amount must meet minimum threshold
    - Blocks self-referral or blocked accounts
    """
    ref = await session.scalar(select(Referral).where(Referral.referred_user_id == buyer.id))
    if not ref or ref.status != "pending":
        return None

    min_order = await _get_decimal_setting(session, "referral_min_order_uzs", settings.referral_min_order_uzs)
    if order_amount < min_order:
        return None

    referrer = await session.get(User, ref.referrer_id)
    if not referrer or referrer.is_blocked or referrer.id == buyer.id:
        ref.status = "rejected"
        ref.fraud_flag = True
        ref.fraud_reason = "Taklif qiluvchi bloklangan yoki noto'g'ri bog'lanish."
        await session.flush()
        return None

    bonus = await _get_decimal_setting(session, "referral_bonus_uzs", settings.referral_bonus_uzs)
    if bonus <= Decimal("0.00"):
        return None

    ref.status = "rewarded"
    ref.bonus_amount = bonus
    ref.reward_given_at = datetime.now(timezone.utc)

    await adjust_user_balance(
        session=session,
        user=referrer,
        delta=bonus,
        tx_type="referral_bonus",
        description=f"Referal bonusi (Taklif qilingan ID: {buyer.telegram_id})",
    )
    return referrer, bonus


async def get_user_referral_stats(session: AsyncSession, user_id: int) -> Dict[str, Any]:
    total_invited = await session.scalar(
        select(func.count(Referral.id)).where(Referral.referrer_id == user_id)
    )
    rewarded_count = await session.scalar(
        select(func.count(Referral.id)).where(
            Referral.referrer_id == user_id,
            Referral.status == "rewarded",
        )
    )
    total_earned = await session.scalar(
        select(func.coalesce(func.sum(Referral.bonus_amount), 0)).where(
            Referral.referrer_id == user_id,
            Referral.status == "rewarded",
        )
    )
    return {
        "total_invited": int(total_invited or 0),
        "rewarded_count": int(rewarded_count or 0),
        "total_earned": Decimal(str(total_earned or 0)),
    }


async def get_admin_referral_overview(session: AsyncSession) -> Dict[str, Any]:
    total_refs = await session.scalar(select(func.count(Referral.id)))
    rewarded_refs = await session.scalar(
        select(func.count(Referral.id)).where(Referral.status == "rewarded")
    )
    fraud_refs = await session.scalar(
        select(func.count(Referral.id)).where(Referral.fraud_flag.is_(True))
    )
    total_paid = await session.scalar(
        select(func.coalesce(func.sum(Referral.bonus_amount), 0)).where(Referral.status == "rewarded")
    )

    top_rows = (
        await session.execute(
            select(
                User.telegram_id,
                User.username,
                func.count(Referral.id).label("cnt"),
                func.coalesce(func.sum(Referral.bonus_amount), 0).label("earned"),
            )
            .join(Referral, Referral.referrer_id == User.id)
            .group_by(User.id, User.telegram_id, User.username)
            .order_by(desc("cnt"))
            .limit(5)
        )
    ).all()

    return {
        "total_refs": int(total_refs or 0),
        "rewarded_refs": int(rewarded_refs or 0),
        "fraud_refs": int(fraud_refs or 0),
        "total_paid": Decimal(str(total_paid or 0)),
        "top_referrers": [
            {
                "telegram_id": r.telegram_id,
                "username": r.username,
                "count": int(r.cnt),
                "earned": Decimal(str(r.earned)),
            }
            for r in top_rows
        ],
    }
