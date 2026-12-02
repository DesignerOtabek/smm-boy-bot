from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import aiohttp

from .base import BaseProvider, ProviderResult, ProviderServiceItem

logger = logging.getLogger(__name__)


class SmmPanelProvider(BaseProvider):
    """Standard SMM Panel v2 API client (POST form data: key, action, ...)."""

    provider_type = "smm"

    async def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = {"key": self.api_key, **payload}
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(self.api_url, data=data) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)

    async def place_order(
        self,
        service_id: str,
        target: str,
        quantity: int,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result("SMM API provayder sozlanmagan.")
        try:
            res = await self._post(
                {
                    "action": "add",
                    "service": service_id,
                    "link": target,
                    "quantity": quantity,
                }
            )
            if isinstance(res, dict) and "order" in res:
                return ProviderResult(
                    success=True,
                    external_order_id=str(res["order"]),
                    provider_status="Processing",
                    message="SMM buyurtma provayderga yuborildi.",
                    raw_response=res,
                )
            error_msg = res.get("error", "Noma'lum provayder xatosi") if isinstance(res, dict) else "Noto'g'ri javob"
            return ProviderResult(
                success=False,
                provider_status="error",
                message=str(error_msg),
                raw_response=res if isinstance(res, dict) else {"raw": str(res)},
            )
        except Exception as exc:
            logger.exception("SMM provider place_order error")
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"SMM API bilan bog'lanishda xatolik: {exc}",
            )

    async def check_status(self, external_order_id: str) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result("SMM API provayder sozlanmagan.")
        try:
            res = await self._post({"action": "status", "order": external_order_id})
            status_str = str(res.get("status", "Pending"))
            mapped = self._map_status(status_str)
            return ProviderResult(
                success=True,
                external_order_id=external_order_id,
                provider_status=mapped,
                message=f"Holat: {status_str}",
                raw_response=res,
            )
        except Exception as exc:
            logger.exception("SMM provider check_status error")
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Holatni tekshirib bo'lmadi: {exc}",
            )

    async def health_check(self) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result("SMM API URL yoki kalit kiritilmagan.")
        try:
            res = await self._post({"action": "balance"})
            if isinstance(res, dict) and "balance" in res:
                return ProviderResult(
                    success=True,
                    provider_status="ok",
                    message=f"Ulangan. Balans: {res.get('balance')} {res.get('currency', '')}".strip(),
                    raw_response=res,
                )
            return ProviderResult(
                success=False,
                provider_status="error",
                message=str(res.get("error", "API kalit noto'g'ri")),
                raw_response=res if isinstance(res, dict) else {},
            )
        except Exception as exc:
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Ulanish xatosi: {exc}",
            )

    async def get_services(self) -> List[ProviderServiceItem]:
        if not self.is_configured:
            return []
        try:
            res = await self._post({"action": "services"})
            if not isinstance(res, list):
                return []
            items: List[ProviderServiceItem] = []
            for row in res[:100]:
                items.append(
                    ProviderServiceItem(
                        service_id=str(row.get("service", "")),
                        name=str(row.get("name", "")),
                        rate=str(row.get("rate", "0")),
                        min_qty=int(row.get("min", 1)),
                        max_qty=int(row.get("max", 10000)),
                        category=str(row.get("category", "")),
                    )
                )
            return items
        except Exception:
            logger.exception("SMM get_services failed")
            return []

    async def refill_order(self, external_order_id: str) -> ProviderResult:
        """Request refill for an eligible SMM order."""
        if not self.is_configured:
            return self._unavailable_result("SMM API provayder sozlanmagan.")
        try:
            res = await self._post({"action": "refill", "order": external_order_id})
            if isinstance(res, dict) and res.get("refill"):
                return ProviderResult(
                    success=True,
                    external_order_id=external_order_id,
                    provider_status="Processing",
                    message=f"Refill so'rovi yuborildi (ID: {res['refill']}).",
                    raw_response=res,
                )
            return ProviderResult(
                success=False,
                provider_status="error",
                message=str(res.get("error", "Refill rad etildi")) if isinstance(res, dict) else "Xato",
                raw_response=res if isinstance(res, dict) else {},
            )
        except Exception as exc:
            return ProviderResult(success=False, unavailable=True, message=f"Refill xatosi: {exc}")

    @staticmethod
    def _map_status(raw_status: str) -> str:
        s = raw_status.strip().lower()
        if s in {"completed", "complete"}:
            return "Completed"
        if s in {"in progress", "processing", "pending", "partial"}:
            return "Processing"
        if s in {"canceled", "cancelled", "refunded"}:
            return "Refunded"
        return "Processing"
