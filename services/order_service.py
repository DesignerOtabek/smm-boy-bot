from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import Settings
from database.models import Category, Order, Payment, Product, PromoCode, ProviderConfig, User
from providers.registry import build_provider_client
from services.notification_service import NotificationService
from services.promo_service import mark_promo_used_for_order, validate_promo_for_order
from services.referral_service import process_referral_reward_if_eligible
from services.user_service import adjust_user_balance
from utils.security import generate_idempotency_key, generate_order_code, generate_payment_code


def calculate_order_pricing(
    product: Product,
    quantity: int,
    discount_amount: Decimal = Decimal("0.00"),
) -> Tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (unit_price, subtotal, discount, final_total)."""
    unit_price = Decimal(product.price) / Decimal(max(1, product.price_unit))
    subtotal = (unit_price * Decimal(quantity)).quantize(Decimal("0.01"))
    discount = min(subtotal, Decimal(discount_amount)).quantize(Decimal("0.01"))
    total = max(Decimal("0.00"), subtotal - discount).quantize(Decimal("0.01"))
    return unit_price.quantize(Decimal("0.0001")), subtotal, discount, total


async def check_product_availability(session: AsyncSession, product: Product) -> Tuple[bool, str]:
    """Ensure product, its category, and (if delivery_type=='api') its provider are ready."""
    if not product.is_active:
        return False, "⚠️ Ushbu xizmat vaqtincha o'chirilgan."
    category = await session.get(Category, product.category_id)
    if category and not category.is_active:
        return False, "⚠️ Ushbu kategoriya vaqtincha yopiq."
    if product.delivery_type == "api":
        provider_cfg = await session.get(ProviderConfig, product.provider_id) if product.provider_id else None
        provider = build_provider_client(provider_cfg)
        if not provider.is_configured:
            return (
                False,
                "⚠️ Ushbu xizmat uchun tashqi API provayder hali sozlanmagan yoki o'chirilgan.\n"
                "Buyurtma berish vaqtincha mavjud emas (soxta tranzaksiya bajarilmaydi).",
            )
    return True, ""


async def create_order(
    session: AsyncSession,
    user: User,
    product: Product,
    quantity: int,
    target_input: str,
    promo_code_str: Optional[str] = None,
) -> Tuple[bool, Optional[Order], str]:
    """Create a Pending order with strict input validation and duplicate-order protection."""
    available, reason = await check_product_availability(session, product)
    if not available:
        return False, None, reason

    if quantity < product.min_quantity or quantity > product.max_quantity:
        return (
            False,
            None,
            f"❌ Miqdor {product.min_quantity:,} dan {product.max_quantity:,} gacha bo'lishi kerak.",
        )

    # Anti-duplicate order guard (same user, product, target, quantity within 15s while Pending)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=15)
    recent_dup = await session.scalar(
        select(Order)
        .where(
            Order.user_id == user.id,
            Order.product_id == product.id,
            Order.target_input == target_input,
            Order.quantity == quantity,
            Order.status == "Pending",
            Order.created_at >= cutoff,
        )
        .order_by(desc(Order.id))
        .limit(1)
    )
    if recent_dup:
        return True, recent_dup, "ℹ️ Mavjud kutilayotgan buyurtma qayta ochildi (takroriy buyurtma oldi olindi)."

    unit_price, subtotal, _, _ = calculate_order_pricing(product, quantity)

    promo_obj: Optional[PromoCode] = None
    discount = Decimal("0.00")
    if promo_code_str:
        ok, promo_obj, discount, msg = await validate_promo_for_order(session, user, promo_code_str, subtotal)
        if not ok:
            return False, None, msg

    _, _, discount, final_total = calculate_order_pricing(product, quantity, discount)

    order_code = generate_order_code()
    while await session.scalar(select(Order.id).where(Order.order_code == order_code)):
        order_code = generate_order_code()

    order = Order(
        order_code=order_code,
        user_id=user.id,
        product_id=product.id,
        category_id=product.category_id,
        quantity=quantity,
        unit_price=unit_price.quantize(Decimal("0.01")),
        discount_amount=discount,
        total_amount=final_total,
        promo_code_id=promo_obj.id if promo_obj else None,
        target_input=target_input,
        status="Pending",
        idempotency_key=generate_idempotency_key(str(user.id), str(product.id), target_input, str(quantity)),
    )
    session.add(order)
    await session.flush()

    if promo_obj:
        await mark_promo_used_for_order(session, promo_obj, user.id, order.id, discount)

    user.total_orders += 1
    await session.flush()
    return True, order, "✅ Buyurtma yaratildi."


async def dispatch_paid_order(
    session: AsyncSession,
    order: Order,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Dispatch a Paid order either to an external API provider or to manual operator processing."""
    product = await session.scalar(
        select(Product).options(selectinload(Product.provider)).where(Product.id == order.product_id)
    )
    if not product:
        return False, "Mahsulot topilmadi."

    if product.delivery_type == "api":
        provider = build_provider_client(product.provider)
        if not provider.is_configured:
            order.provider_status = "unavailable"
            order.admin_note = "API provayder sozlanmagan; buyurtma to'langan holatda qoldi."
            await session.flush()
            return False, "⚠️ Tashqi API provayder sozlanmagan. Buyurtma qo'lda tekshirish uchun qoldirildi."

        service_id = product.external_service_id or str(product.id)
        result = await provider.place_order(
            service_id=service_id,
            target=order.target_input,
            quantity=order.quantity,
            metadata={"order_code": order.order_code},
        )
        order.provider_response = result.raw_response
        order.provider_status = result.provider_status
        if result.success:
            order.external_order_id = result.external_order_id
            order.status = "Processing"
            await session.flush()
            return True, result.message
        else:
            order.admin_note = result.message
            await session.flush()
            return False, result.message

    # Manual fulfillment workflow
    order.status = "Processing"
    order.provider_status = "manual_queue"
    await session.flush()
    return True, "Buyurtma operator tomonidan bajarish jarayoniga o'tkazildi."


async def mark_order_paid_and_process(
    session: AsyncSession,
    settings: Settings,
    order: Order,
    payment_method: str,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Transition a Pending order to Paid, dispatch it, check referral reward, and notify."""
    if order.status != "Pending":
        return False, f"Buyurtma allaqachon '{order.status}' holatida."

    order.status = "Paid"
    order.payment_method = payment_method
    await session.flush()

    user = await session.get(User, order.user_id)
    product = await session.get(Product, order.product_id)

    ok_dispatch, dispatch_msg = await dispatch_paid_order(session, order, notifier=notifier)

    if user:
        if notifier:
            await notifier.notify_new_order(
                session,
                user,
                order,
                product.name if product else f"Mahsulot #{order.product_id}",
            )
        ref_reward = await process_referral_reward_if_eligible(
            session=session,
            settings=settings,
            buyer=user,
            order_amount=order.total_amount,
        )
        if ref_reward and notifier:
            referrer, bonus = ref_reward
            await notifier.notify_referral_bonus(referrer, bonus, user.username)

    return ok_dispatch, dispatch_msg


async def pay_order_with_balance(
    session: AsyncSession,
    settings: Settings,
    user: User,
    order: Order,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Atomically pay for a Pending order using the user's internal wallet balance."""
    if order.user_id != user.id:
        return False, "❌ Siz faqat o'z buyurtmalaringizni to'lay olasiz."
    if order.status != "Pending":
        return False, f"ℹ️ Ushbu buyurtma allaqachon '{order.status}' holatida."

    # Re-check provider availability before deducting money for API-based products
    product = await session.scalar(
        select(Product)
        .options(selectinload(Product.provider), selectinload(Product.category))
        .where(Product.id == order.product_id)
    )
    if product:
        avail, reason = await check_product_availability(session, product)
        if not avail:
            return False, reason

    if Decimal(user.balance) < Decimal(order.total_amount):
        deficit = Decimal(order.total_amount) - Decimal(user.balance)
        return (
            False,
            f"❌ Balansingizda mablag' yetarli emas.\n"
            f"Kerakli summa: <b>{order.total_amount:,.0f} so'm</b>\n"
            f"Joriy balans: <b>{user.balance:,.0f} so'm</b>\n"
            f"Yetishmayotgan summa: <b>{deficit:,.0f} so'm</b>",
        )

    payment = Payment(
        payment_code=generate_payment_code(),
        user_id=user.id,
        order_id=order.id,
        amount=order.total_amount,
        currency="UZS",
        method="balance",
        purpose="order_payment",
        status="Paid",
        idempotency_key=generate_idempotency_key("bal_pay", str(order.id), str(user.id)),
        paid_at=datetime.now(timezone.utc),
    )
    session.add(payment)
    await session.flush()

    if order.total_amount > Decimal("0.00"):
        await adjust_user_balance(
            session=session,
            user=user,
            delta=-order.total_amount,
            tx_type="purchase",
            description=f"Buyurtma to'lovi: {order.order_code}",
            order_id=order.id,
            payment_id=payment.id,
        )

    ok_dispatch, dispatch_msg = await mark_order_paid_and_process(
        session=session,
        settings=settings,
        order=order,
        payment_method="balance",
        notifier=notifier,
    )
    if not ok_dispatch:
        return True, f"✅ To'lov qabul qilindi, lekin provayder xabari: {dispatch_msg}"
    return True, "✅ Buyurtma muvaffaqiyatli to'landi va ishga tushirildi!"


async def cancel_order_by_user(
    session: AsyncSession,
    user: User,
    order: Order,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Allow user to cancel eligible orders (Pending or Paid without external dispatch)."""
    if order.user_id != user.id:
        return False, "❌ Ruxsat berilmagan."

    if order.status == "Pending":
        order.status = "Cancelled"
        order.admin_note = "Foydalanuvchi tomonidan bekor qilindi."
        await session.flush()
        if notifier:
            await notifier.notify_order_status_changed(user, order, "Buyurtma bekor qilindi.")
        return True, "✅ Buyurtma bekor qilindi."

    if order.status == "Paid" and not order.external_order_id:
        refund_amount = Decimal(order.total_amount)
        order.status = "Refunded"
        order.admin_note = "Foydalanuvchi tomonidan bekor qilindi va mablag' qaytarildi."
        if refund_amount > Decimal("0.00"):
            await adjust_user_balance(
                session=session,
                user=user,
                delta=refund_amount,
                tx_type="refund",
                description=f"Buyurtma bekor qilindi: {order.order_code}",
                order_id=order.id,
            )
        await session.flush()
        if notifier:
            await notifier.notify_refund(user, order, refund_amount)
        return True, f"✅ Buyurtma bekor qilindi va {refund_amount:,.0f} so'm balansingizga qaytarildi."

    return False, f"❌ '{order.status}' holatidagi buyurtmani bekor qilib bo'lmaydi."


async def admin_update_order_status(
    session: AsyncSession,
    order: Order,
    new_status: str,
    note: str = "",
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Admin transition for order status including safe idempotent refund."""
    valid_statuses = {"Pending", "Paid", "Processing", "Completed", "Cancelled", "Refunded"}
    if new_status not in valid_statuses:
        return False, "❌ Noto'g'ri buyurtma holati."

    old_status = order.status
    if old_status == new_status:
        return False, f"ℹ️ Buyurtma allaqachon '{new_status}' holatida."

    user = await session.get(User, order.user_id)

    if new_status == "Refunded":
        if old_status in {"Cancelled", "Refunded"}:
            return False, "❌ Ushbu buyurtma allaqachon bekor qilingan yoki qaytarilgan."
        if old_status == "Pending":
            order.status = "Cancelled"
            order.admin_note = note or "Admin tomonidan bekor qilindi."
            await session.flush()
            if user and notifier:
                await notifier.notify_order_status_changed(user, order, order.admin_note)
            return True, "✅ To'lanmagan buyurtma bekor qilindi."

        refund_amount = Decimal(order.total_amount)
        order.status = "Refunded"
        order.admin_note = note or "Admin tomonidan mablag' qaytarildi."
        if user and refund_amount > Decimal("0.00"):
            await adjust_user_balance(
                session=session,
                user=user,
                delta=refund_amount,
                tx_type="refund",
                description=f"Admin refund: {order.order_code}",
                order_id=order.id,
            )
        await session.flush()
        if user and notifier:
            await notifier.notify_refund(user, order, refund_amount)
        return True, f"✅ {refund_amount:,.0f} so'm mijoz balansiga qaytarildi."

    order.status = new_status
    if note:
        order.admin_note = note
    if new_status == "Completed":
        order.completed_at = datetime.now(timezone.utc)
        if old_status != "Completed" and user:
            user.completed_orders += 1

    await session.flush()
    if user and notifier:
        await notifier.notify_order_status_changed(user, order, note)
    return True, f"✅ Buyurtma holati '{new_status}' ga o'zgartirildi."


async def sync_order_with_provider(
    session: AsyncSession,
    order: Order,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """Fetch live order status from the configured provider API."""
    if not order.external_order_id:
        return False, "ℹ️ Bu buyurtmada tashqi provayder ID mavjud emas."

    product = await session.scalar(
        select(Product).options(selectinload(Product.provider)).where(Product.id == order.product_id)
    )
    if not product or not product.provider:
        return False, "⚠️ Provayder biriktirilmagan."

    provider = build_provider_client(product.provider)
    if not provider.is_configured:
        return False, "⚠️ Provayder API sozlanmagan."

    res = await provider.check_status(order.external_order_id)
    if not res.success:
        return False, res.message

    order.provider_status = res.provider_status
    order.provider_response = res.raw_response
    if res.provider_status in {"Completed", "Cancelled", "Refunded"} and order.status != res.provider_status:
        await admin_update_order_status(
            session=session,
            order=order,
            new_status=res.provider_status,
            note="Provayder API orqali yangilandi.",
            notifier=notifier,
        )
    else:
        await session.flush()
    return True, f"🔄 Provayder holati: {res.provider_status}"


async def list_user_orders(
    session: AsyncSession,
    user_id: int,
    limit: int = 10,
    offset: int = 0,
) -> List[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.product))
        .where(Order.user_id == user_id)
        .order_by(desc(Order.created_at), desc(Order.id))
        .offset(offset)
        .limit(limit)
    )
    return list((await session.scalars(stmt)).all())


async def get_order_by_id(session: AsyncSession, order_id: int) -> Optional[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.product), selectinload(Order.user))
        .where(Order.id == order_id)
    )
    return await session.scalar(stmt)


async def get_order_by_code(session: AsyncSession, order_code: str) -> Optional[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.product), selectinload(Order.user))
        .where(Order.order_code == order_code.strip().upper())
    )
    return await session.scalar(stmt)
