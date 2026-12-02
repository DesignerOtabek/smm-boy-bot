from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import aiohttp

from .base import BaseProvider, ProviderResult

logger = logging.getLogger(__name__)


class RestOrderProvider(BaseProvider):
    """Generic authenticated REST API client for Digital, Game Top-Up, and Telegram Goods providers."""

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }

    async def place_order(
        self,
        service_id: str,
        target: str,
        quantity: int,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result(f"{self.provider_type.upper()} API provayder sozlanmagan.")
        payload = {
            "service_id": service_id,
            "target": target,
            "quantity": quantity,
            "metadata": metadata or {},
        }
        timeout = aiohttp.ClientTimeout(total=20)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=self._headers()) as session:
                async with session.post(f"{self.api_url}/orders", json=payload) as resp:
                    body = await resp.json(content_type=None)
                    if resp.status in (200, 201) and isinstance(body, dict) and body.get("order_id"):
                        return ProviderResult(
                            success=True,
                            external_order_id=str(body["order_id"]),
                            provider_status=str(body.get("status", "Processing")),
                            message=str(body.get("message", "Buyurtma provayderga uzatildi.")),
                            raw_response=body,
                        )
                    return ProviderResult(
                        success=False,
                        provider_status="error",
                        message=str(body.get("error") or body.get("message") or f"HTTP {resp.status}"),
                        raw_response=body if isinstance(body, dict) else {"raw": str(body)},
                    )
        except Exception as exc:
            logger.exception("Provider %s place_order failed", self.provider_type)
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Provayder API bilan bog'lanishda xatolik: {exc}",
            )

    async def check_status(self, external_order_id: str) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result(f"{self.provider_type.upper()} API provayder sozlanmagan.")
        timeout = aiohttp.ClientTimeout(total=15)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=self._headers()) as session:
                async with session.get(f"{self.api_url}/orders/{external_order_id}") as resp:
                    body = await resp.json(content_type=None)
                    if resp.status == 200 and isinstance(body, dict):
                        return ProviderResult(
                            success=True,
                            external_order_id=external_order_id,
                            provider_status=str(body.get("status", "Processing")),
                            message=str(body.get("message", "Holat yangilandi")),
                            raw_response=body,
                        )
                    return ProviderResult(
                        success=False,
                        provider_status="error",
                        message=f"HTTP {resp.status}",
                        raw_response=body if isinstance(body, dict) else {},
                    )
        except Exception as exc:
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Holat tekshirish xatosi: {exc}",
            )

    async def health_check(self) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result("API URL yoki kalit kiritilmagan.")
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=self._headers()) as session:
                async with session.get(f"{self.api_url}/health") as resp:
                    if resp.status == 200:
                        return ProviderResult(
                            success=True,
                            provider_status="ok",
                            message="Provayder API faol va tayyor.",
                        )
                    return ProviderResult(
                        success=False,
                        provider_status="error",
                        message=f"Provayder javob kodi: HTTP {resp.status}",
                    )
        except Exception as exc:
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Ulanish xatosi: {exc}",
            )


class DigitalProductProvider(RestOrderProvider):
    """Digital product / license / subscription provider adapter."""
    provider_type = "digital"


class GameTopUpProvider(RestOrderProvider):
    """Online game top-up (UC, Diamonds, Points) provider adapter."""
    provider_type = "game_topup"


class TelegramGoodsProvider(RestOrderProvider):
    """Telegram Stars / Fragment / Gifts / Usernames official API adapter."""
    provider_type = "telegram_goods"
