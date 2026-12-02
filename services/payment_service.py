from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import Settings
from database.models import Order, Payment, Setting, User
from payments import ClickGateway, ManualPaymentGateway, PaymeGateway, TelegramStarsGateway
from payments.base import PaymentInitResult
from services.notification_service import NotificationService
from services.order_service import mark_order_paid_and_process
from services.user_service import adjust_user_balance
from utils.security import generate_idempotency_key, generate_payment_code


async def _get_setting_str(session: AsyncSession, key: str, default: str) -> str:
    row = await session.get(Setting, key)
    return row.value if row and row.value is not None else default


async def _get_stars_rate(session: AsyncSession, settings: Settings) -> Decimal:
    raw = await _get_setting_str(session, "stars_to_uzs_rate", str(settings.stars_to_uzs_rate))
    try:
        val = Decimal(raw)
        return val if val > 0 else settings.stars_to_uzs_rate
    except Exception:
        return settings.stars_to_uzs_rate


async def create_payment_intent(
    session: AsyncSession,
    settings: Settings,
    user: User,
    amount_uzs: Decimal,
    method: str,
    purpose: str = "balance_topup",
    order: Optional[Order] = None,
) -> Tuple[bool, Optional[Payment], Optional[PaymentInitResult], str]:
    """
    Create a Payment record and initialize checkout data.
    Never marks a payment as Paid here! Includes duplicate-payment protection.
    """
    amount_uzs = Decimal(amount_uzs).quantize(Decimal("0.01"))
    if amount_uzs <= Decimal("0.00"):
        return False, None, None, "❌ To'lov summasi 0 dan katta bo'lishi kerak."

    if purpose == "order_payment" and order is None:
        return False, None, None, "❌ Buyurtma topilmadi."

    if order is not None and order.status != "Pending":
        return False, None, None, f"ℹ️ Ushbu buyurtma allaqachon '{order.status}' holatida."

    # Duplicate pending payment protection within 20 seconds
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=20)
    existing = await session.scalar(
        select(Payment)
        .where(
            Payment.user_id == user.id,
            Payment.method == method,
            Payment.purpose == purpose,
            Payment.order_id == (order.id if order else None),
            Payment.amount == amount_uzs,
            Payment.status == "Pending",
            Payment.created_at >= cutoff,
        )
        .order_by(desc(Payment.id))
        .limit(1)
    )

    if method == "stars":
        rate = await _get_stars_rate(session, settings)
        gateway = TelegramStarsGateway(settings, stars_to_uzs_rate=rate)
    elif method == "click":
        gateway = ClickGateway(settings)
    elif method == "payme":
        gateway = PaymeGateway(settings)
    elif method == "manual":
        card = await _get_setting_str(session, "manual_payment_card", settings.manual_payment_card)
        holder = await _get_setting_str(session, "manual_payment_holder", settings.manual_payment_holder)
        phone = await _get_setting_str(session, "manual_payment_phone", settings.manual_payment_phone)
        sup = await _get_setting_str(session, "support_username", settings.support_username)
        gateway = ManualPaymentGateway(
            settings,
            card_number=card,
            card_holder=holder,
            card_phone=phone,
            support_username=sup,
        )
    else:
        return False, None, None, "❌ Noto'g'ri to'lov usuli."

    if not gateway.is_available():
        init_res = gateway.create_checkout("N/A", amount_uzs, "SMM BOY BOT")
        return False, None, init_res, init_res.instructions

    if existing:
        init_res = gateway.create_checkout(
            existing.payment_code,
            amount_uzs,
            f"SMM BOY BOT | {existing.payment_code}",
            return_url=f"https://t.me/{settings.bot_username}",
        )
        return True, existing, init_res, "✅ Mavjud to'lov sessiyasi ochildi."

    payment_code = generate_payment_code()
    while await session.scalar(select(Payment.id).where(Payment.payment_code == payment_code)):
        payment_code = generate_payment_code()

    init_res = gateway.create_checkout(
        payment_code=payment_code,
        amount_uzs=amount_uzs,
        description=f"SMM BOY BOT | {payment_code}",
        return_url=f"https://t.me/{settings.bot_username}",
    )

    payment = Payment(
        payment_code=payment_code,
        user_id=user.id,
        order_id=order.id if order else None,
        amount=amount_uzs,
        currency="XTR" if method == "stars" else "UZS",
        stars_amount=init_res.stars_amount,
        method=method,
        purpose=purpose,
        status="Pending",
        idempotency_key=generate_idempotency_key(str(user.id), method, purpose, str(amount_uzs)),
    )
    session.add(payment)
    await session.flush()
    return True, payment, init_res, "✅ To'lov yaratildi."


async def submit_manual_payment_receipt(
    session: AsyncSession,
    payment: Payment,
    receipt_file_id: Optional[str] = None,
    note: Optional[str] = None,
) -> Tuple[bool, str]:
    """Attach receipt photo or transaction note and move manual payment to AwaitingVerification."""
    if payment.method != "manual":
        return False, "❌ Bu to'lov qo'lda tekshirish turida emas."
    if payment.status not in {"Pending", "AwaitingVerification"}:
        return False, f"ℹ️ Ushbu to'lov holati: {payment.status}"

    payment.receipt_file_id = receipt_file_id or payment.receipt_file_id
    payment.verification_note = (note or "").strip()[:500] or payment.verification_note
    payment.status = "AwaitingVerification"
    await session.flush()
    return True, "✅ Chek qabul qilindi! Admin tekshirib tasdiqlashini kuting."


async def confirm_verified_payment(
    session: AsyncSession,
    settings: Settings,
    payment: Payment,
    provider_transaction_id: Optional[str] = None,
    verified_by_admin_id: Optional[int] = None,
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    """
    Idempotently finalize a verified payment (from Stars, Click, Payme, or Admin confirmation).
    Prevents duplicate credits using status guard and unique provider_transaction_id.
    """
    if payment.status == "Paid":
        return False, "ℹ️ Ushbu to'lov allaqachon tasdiqlangan (takroriy tasdiqlash bloklandi)."
    if payment.status in {"Failed", "Cancelled", "Refunded"}:
        return False, f"❌ '{payment.status}' holatidagi to'lovni tasdiqlab bo'lmaydi."

    if provider_transaction_id:
        dup_tx = await session.scalar(
            select(Payment.id).where(
                Payment.provider_transaction_id == provider_transaction_id,
                Payment.id != payment.id,
            )
        )
        if dup_tx:
            return False, "❌ Ushbu tashqi tranzaksiya ID allaqachon ishlatilgan."
        payment.provider_transaction_id = provider_transaction_id

    payment.status = "Paid"
    payment.verified_by_admin_id = verified_by_admin_id
    payment.paid_at = datetime.now(timezone.utc)
    await session.flush()

    user = await session.get(User, payment.user_id)
    if not user:
        return False, "❌ Foydalanuvchi topilmadi."

    if payment.purpose == "balance_topup":
        await adjust_user_balance(
            session=session,
            user=user,
            delta=payment.amount,
            tx_type="deposit",
            description=f"Balans to'ldirish ({payment.method.upper()}): {payment.payment_code}",
            payment_id=payment.id,
        )
        await session.flush()
        if notifier:
            await notifier.notify_payment_success(user, payment)
        return True, "✅ To'lov tasdiqlandi va balans to'ldirildi."

    if payment.purpose == "order_payment" and payment.order_id:
        order = await session.get(Order, payment.order_id)
        if not order:
            return False, "❌ Buyurtma topilmadi."

        if notifier:
            await notifier.notify_payment_success(user, payment)

        if order.status == "Pending":
            await mark_order_paid_and_process(
                session=session,
                settings=settings,
                order=order,
                payment_method=payment.method,
                notifier=notifier,
            )
        return True, "✅ Buyurtma to'lovi tasdiqlandi va ishga tushirildi."

    return True, "✅ To'lov tasdiqlandi."


async def reject_manual_payment(
    session: AsyncSession,
    payment: Payment,
    admin_telegram_id: int,
    reason: str = "Chek tasdiqlanmadi.",
    notifier: Optional[NotificationService] = None,
) -> Tuple[bool, str]:
    if payment.status == "Paid":
        return False, "❌ Tasdiqlangan to'lovni rad etib bo'lmaydi."
    if payment.status in {"Failed", "Cancelled"}:
        return False, "ℹ️ To'lov allaqachon rad etilgan."

    payment.status = "Failed"
    payment.verified_by_admin_id = admin_telegram_id
    payment.verification_note = reason
    await session.flush()

    user = await session.get(User, payment.user_id)
    if user and notifier:
        await notifier.send_to_user(
            user.telegram_id,
            f"❌ <b>TO'LOV RAD ETILDI</b>\n\n"
            f"🔹 To'lov kodi: <code>{payment.payment_code}</code>\n"
            f"🔹 Sabab: <i>{reason}</i>",
        )
    return True, "✅ To'lov rad etildi va foydalanuvchi xabardor qilindi."


async def get_payment_by_code(session: AsyncSession, payment_code: str) -> Optional[Payment]:
    stmt = select(Payment).options(selectinload(Payment.user)).where(Payment.payment_code == payment_code.strip().upper())
    return await session.scalar(stmt)


async def get_payment_by_id(session: AsyncSession, payment_id: int) -> Optional[Payment]:
    stmt = select(Payment).options(selectinload(Payment.user)).where(Payment.id == payment_id)
    return await session.scalar(stmt)


async def list_pending_manual_payments(session: AsyncSession, limit: int = 15) -> List[Payment]:
    stmt = (
        select(Payment)
        .options(selectinload(Payment.user))
        .where(Payment.method == "manual", Payment.status == "AwaitingVerification")
        .order_by(desc(Payment.created_at))
        .limit(limit)
    )
    return list((await session.scalars(stmt)).all())
