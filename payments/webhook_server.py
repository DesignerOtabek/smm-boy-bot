from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from config import Settings
from payments.click import ClickGateway
from payments.payme import PaymeGateway
from services.notification_service import NotificationService
from services.payment_service import confirm_verified_payment, get_payment_by_code

logger = logging.getLogger(__name__)


def create_webhook_app(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    notifier: NotificationService,
) -> FastAPI:
    """Create FastAPI app handling official Click.uz and Payme.uz Merchant webhooks."""

    app = FastAPI(title="SMM BOY BOT Payment Webhooks", version="1.0.0")
    click_gw = ClickGateway(settings)
    payme_gw = PaymeGateway(settings)

    @app.get("/")
    async def root() -> Dict[str, str]:
        return {"status": "ok", "service": "smm_boy_bot"}

    @app.get("/health")
    async def health() -> Dict[str, str]:
        return {"status": "ok", "service": "smm_boy_bot_payments"}

    @app.post("/webhooks/click")
    async def click_webhook(request: Request) -> JSONResponse:
        """
        Official Click Shop API prepare (action=0) and complete (action=1) endpoint.
        Verifies MD5 sign_string before touching payment status.
        """
        form = dict(await request.form())
        click_trans_id = str(form.get("click_trans_id", ""))
        merchant_trans_id = str(form.get("merchant_trans_id", ""))
        action = str(form.get("action", ""))
        error_code = int(form.get("error", 0) or 0)
        amount_str = str(form.get("amount", "0"))

        if not click_gw.verify_callback(form):
            return JSONResponse(
                {
                    "click_trans_id": click_trans_id,
                    "merchant_trans_id": merchant_trans_id,
                    "error": -1,
                    "error_note": "SIGN CHECK FAILED!",
                }
            )

        async with session_factory() as session:
            payment = await get_payment_by_code(session, merchant_trans_id)
            if not payment:
                return JSONResponse({"error": -5, "error_note": "User/Payment does not exist"})

            try:
                req_amount = Decimal(amount_str).quantize(Decimal("0.01"))
            except Exception:
                req_amount = Decimal("-1")

            if req_amount != Decimal(payment.amount).quantize(Decimal("0.01")):
                return JSONResponse({"error": -2, "error_note": "Incorrect parameter amount"})

            if payment.status == "Paid":
                return JSONResponse({"error": -4, "error_note": "Already paid"})

            if action == "0":  # Prepare
                payment.payload_data = {"click_prepare": form}
                await session.commit()
                return JSONResponse(
                    {
                        "click_trans_id": click_trans_id,
                        "merchant_trans_id": merchant_trans_id,
                        "merchant_prepare_id": payment.id,
                        "error": 0,
                        "error_note": "Success",
                    }
                )

            if action == "1":  # Complete
                if error_code < 0:
                    payment.status = "Cancelled"
                    await session.commit()
                    return JSONResponse({"error": -9, "error_note": "Transaction cancelled"})

                ok, msg = await confirm_verified_payment(
                    session=session,
                    settings=settings,
                    payment=payment,
                    provider_transaction_id=f"click_{click_trans_id}",
                    notifier=notifier,
                )
                await session.commit()
                if not ok:
                    return JSONResponse({"error": -4, "error_note": msg})

                return JSONResponse(
                    {
                        "click_trans_id": click_trans_id,
                        "merchant_trans_id": merchant_trans_id,
                        "merchant_confirm_id": payment.id,
                        "error": 0,
                        "error_note": "Success",
                    }
                )

            return JSONResponse({"error": -3, "error_note": "Action not found"})

    @app.post("/webhooks/payme")
    async def payme_webhook(request: Request) -> JSONResponse:
        """
        Official Payme (Paycom) Merchant JSON-RPC endpoint.
        Verifies Basic Authorization header before processing transactions.
        """
        auth_header = request.headers.get("Authorization", "")
        try:
            body: Dict[str, Any] = await request.json()
        except Exception:
            return JSONResponse({"error": {"code": -32700, "message": "Parse error"}, "id": None})

        rpc_id = body.get("id")
        if not payme_gw.verify_basic_auth(auth_header):
            return JSONResponse(
                {
                    "error": {"code": -32504, "message": "Insufficient privilege to perform this method"},
                    "id": rpc_id,
                }
            )

        method = body.get("method")
        params = body.get("params") or {}
        account = params.get("account") or {}
        payment_code = str(account.get("payment_code", ""))

        async with session_factory() as session:
            if method == "CheckPerformTransaction":
                payment = await get_payment_by_code(session, payment_code)
                if not payment:
                    return JSONResponse(
                        {"error": {"code": -31050, "message": {"uz": "To'lov topilmadi"}}, "id": rpc_id}
                    )
                expected_tiyin = int((Decimal(payment.amount) * Decimal("100")).to_integral_value())
                if int(params.get("amount", 0)) != expected_tiyin:
                    return JSONResponse(
                        {"error": {"code": -31001, "message": {"uz": "Summa mos kelmadi"}}, "id": rpc_id}
                    )
                if payment.status == "Paid":
                    return JSONResponse(
                        {"error": {"code": -31051, "message": {"uz": "Allaqachon to'langan"}}, "id": rpc_id}
                    )
                return JSONResponse({"result": {"allow": True}, "id": rpc_id})

            if method == "CreateTransaction":
                payment = await get_payment_by_code(session, payment_code)
                if not payment:
                    return JSONResponse(
                        {"error": {"code": -31050, "message": {"uz": "To'lov topilmadi"}}, "id": rpc_id}
                    )
                tx_id = str(params.get("id", ""))
                payment.provider_transaction_id = f"payme_{tx_id}"
                payment.payload_data = {"payme_create": params}
                await session.commit()
                return JSONResponse(
                    {
                        "result": {
                            "create_time": int(params.get("time", 0)),
                            "transaction": str(payment.id),
                            "state": 1,
                        },
                        "id": rpc_id,
                    }
                )

            if method == "PerformTransaction":
                tx_id = str(params.get("id", ""))
                from sqlalchemy import select
                from database.models import Payment

                payment = await session.scalar(
                    select(Payment).where(Payment.provider_transaction_id == f"payme_{tx_id}")
                )
                if not payment:
                    return JSONResponse(
                        {"error": {"code": -31003, "message": {"uz": "Tranzaksiya topilmadi"}}, "id": rpc_id}
                    )
                if payment.status != "Paid":
                    await confirm_verified_payment(
                        session=session,
                        settings=settings,
                        payment=payment,
                        provider_transaction_id=f"payme_{tx_id}",
                        notifier=notifier,
                    )
                    await session.commit()

                perform_ms = int((payment.paid_at.timestamp() * 1000)) if payment.paid_at else 0
                return JSONResponse(
                    {
                        "result": {
                            "transaction": str(payment.id),
                            "perform_time": perform_ms,
                            "state": 2,
                        },
                        "id": rpc_id,
                    }
                )

            if method == "CancelTransaction":
                tx_id = str(params.get("id", ""))
                from sqlalchemy import select
                from database.models import Payment

                payment = await session.scalar(
                    select(Payment).where(Payment.provider_transaction_id == f"payme_{tx_id}")
                )
                if not payment:
                    return JSONResponse(
                        {"error": {"code": -31003, "message": {"uz": "Tranzaksiya topilmadi"}}, "id": rpc_id}
                    )
                if payment.status == "Paid":
                    return JSONResponse(
                        {"error": {"code": -31007, "message": {"uz": "Tasdiqlangan to'lovni bekor qilib bo'lmaydi"}}, "id": rpc_id}
                    )
                payment.status = "Cancelled"
                await session.commit()
                return JSONResponse(
                    {"result": {"transaction": str(payment.id), "cancel_time": 1, "state": -1}, "id": rpc_id}
                )

            if method == "CheckTransaction":
                tx_id = str(params.get("id", ""))
                from sqlalchemy import select
                from database.models import Payment

                payment = await session.scalar(
                    select(Payment).where(Payment.provider_transaction_id == f"payme_{tx_id}")
                )
                if not payment:
                    return JSONResponse(
                        {"error": {"code": -31003, "message": {"uz": "Tranzaksiya topilmadi"}}, "id": rpc_id}
                    )
                state = 2 if payment.status == "Paid" else (-1 if payment.status == "Cancelled" else 1)
                return JSONResponse(
                    {
                        "result": {
                            "create_time": int(payment.created_at.timestamp() * 1000),
                            "perform_time": int(payment.paid_at.timestamp() * 1000) if payment.paid_at else 0,
                            "cancel_time": 0,
                            "transaction": str(payment.id),
                            "state": state,
                            "reason": None,
                        },
                        "id": rpc_id,
                    }
                )

        return JSONResponse({"error": {"code": -32601, "message": "Method not found"}, "id": rpc_id})

    return app
