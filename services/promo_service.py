from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import PromoCode, PromoCodeUsage, User
from services.user_service import adjust_user_balance


async def get_promo_by_code(session: AsyncSession, code: str) -> Optional[PromoCode]:
    return await session.scalar(select(PromoCode).where(PromoCode.code == code.strip().upper()))


def _is_promo_valid_base(promo: PromoCode) -> Tuple[bool, str]:
    if not promo.is_active:
        return False, "❌ Ushbu promo-kod hozirda faol emas."
    if promo.used_count >= promo.max_uses:
        return False, "❌ Ushbu promo-koddan foydalanish limiti tugagan."
    if promo.expires_at is not None:
        exp = promo.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            return False, "❌ Ushbu promo-kodning amal qilish muddati tugagan."
    return True, ""


async def validate_promo_for_order(
    session: AsyncSession,
    user: User,
    code: str,
    order_subtotal: Decimal,
) -> Tuple[bool, Optional[PromoCode], Decimal, str]:
    """Validate an order discount promo code (percent or fixed) and return discount amount."""
    promo = await get_promo_by_code(session, code)
    if not promo:
        return False, None, Decimal("0.00"), "❌ Bunday promo-kod topilmadi."

    ok, msg = _is_promo_valid_base(promo)
    if not ok:
        return False, None, Decimal("0.00"), msg

    if promo.discount_type == "balance":
        return False, None, Decimal("0.00"), "❌ Bu balans bonusi kodi. Uni '🎟 Promo-kodlar' bo'limida faollashtiring."

    already_used = await session.scalar(
        select(PromoCodeUsage.id).where(
            PromoCodeUsage.promo_code_id == promo.id,
            PromoCodeUsage.user_id == user.id,
        )
    )
    if already_used:
        return False, None, Decimal("0.00"), "❌ Siz ushbu promo-koddan allaqachon foydalangansiz."

    if order_subtotal < promo.min_order_amount:
        return (
            False,
            None,
            Decimal("0.00"),
            f"❌ Ushbu promo-kod kamida {promo.min_order_amount:,.0f} so'm buyurtmalar uchun amal qiladi.",
        )

    if promo.discount_type == "percent":
        discount = (order_subtotal * promo.value / Decimal("100")).quantize(Decimal("0.01"))
    else:
        discount = min(order_subtotal, promo.value).quantize(Decimal("0.01"))

    return True, promo, discount, f"✅ Promo-kod qo'llandi! Chegirma: {discount:,.0f} so'm"


async def mark_promo_used_for_order(
    session: AsyncSession,
    promo: PromoCode,
    user_id: int,
    order_id: int,
    discount_amount: Decimal,
) -> None:
    promo.used_count += 1
    session.add(
        PromoCodeUsage(
            promo_code_id=promo.id,
            user_id=user_id,
            order_id=order_id,
            bonus_amount=discount_amount,
        )
    )
    await session.flush()


async def redeem_balance_promo(
    session: AsyncSession,
    user: User,
    code: str,
) -> Tuple[bool, Decimal, str]:
    """Activate a balance-credit promo code directly into user's wallet."""
    promo = await get_promo_by_code(session, code)
    if not promo:
        return False, Decimal("0.00"), "❌ Bunday promo-kod topilmadi."

    ok, msg = _is_promo_valid_base(promo)
    if not ok:
        return False, Decimal("0.00"), msg

    if promo.discount_type != "balance":
        return (
            False,
            Decimal("0.00"),
            f"ℹ️ <code>{promo.code}</code> — bu buyurtma uchun chegirma promo-kodi ({promo.value:,.0f} "
            f"{'%' if promo.discount_type == 'percent' else 'so`m'}). Buyurtma rasmiylashtirishda kiriting!",
        )

    already_used = await session.scalar(
        select(PromoCodeUsage.id).where(
            PromoCodeUsage.promo_code_id == promo.id,
            PromoCodeUsage.user_id == user.id,
        )
    )
    if already_used:
        return False, Decimal("0.00"), "❌ Siz ushbu promo-koddan allaqachon foydalangansiz."

    bonus = Decimal(promo.value).quantize(Decimal("0.01"))
    promo.used_count += 1
    session.add(
        PromoCodeUsage(
            promo_code_id=promo.id,
            user_id=user.id,
            bonus_amount=bonus,
        )
    )
    await adjust_user_balance(
        session=session,
        user=user,
        delta=bonus,
        tx_type="promo_bonus",
        description=f"Promo-kod bonusi: {promo.code}",
    )
    return True, bonus, f"✅ Tabriklaymiz! Balansingizga {bonus:,.0f} so'm qo'shildi."


async def create_promo_code(
    session: AsyncSession,
    code: str,
    discount_type: str,
    value: Decimal,
    max_uses: int = 100,
    min_order_amount: Decimal = Decimal("0.00"),
    created_by_admin_id: Optional[int] = None,
) -> PromoCode:
    promo = PromoCode(
        code=code.strip().upper(),
        discount_type=discount_type,
        value=Decimal(value).quantize(Decimal("0.01")),
        max_uses=max(1, max_uses),
        min_order_amount=Decimal(min_order_amount).quantize(Decimal("0.01")),
        is_active=True,
        created_by_admin_id=created_by_admin_id,
    )
    session.add(promo)
    await session.flush()
    return promo


async def list_promo_codes(session: AsyncSession, limit: int = 20) -> List[PromoCode]:
    stmt = select(PromoCode).order_by(desc(PromoCode.created_at)).limit(limit)
    return list((await session.scalars(stmt)).all())


async def toggle_promo_code(session: AsyncSession, promo_id: int) -> Optional[PromoCode]:
    promo = await session.get(PromoCode, promo_id)
    if not promo:
        return None
    promo.is_active = not promo.is_active
    await session.flush()
    return promo
