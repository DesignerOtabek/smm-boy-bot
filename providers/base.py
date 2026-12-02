from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(slots=True)
class ProviderResult:
    """Standardized response from any external fulfillment API provider."""

    success: bool
    unavailable: bool = False
    external_order_id: Optional[str] = None
    provider_status: str = "unknown"
    message: str = ""
    raw_response: Dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ProviderServiceItem:
    """Service catalog item returned by an external provider."""

    service_id: str
    name: str
    rate: str
    min_qty: int
    max_qty: int
    category: str = ""


class BaseProvider(ABC):
    """Abstract base class for SMM, Digital, Game Top-Up, and Telegram Goods providers."""

    provider_type: str = "generic"

    def __init__(self, api_url: str, api_key: str, is_active: bool = False, extra_config: Optional[Dict[str, Any]] = None):
        self.api_url = (api_url or "").strip().rstrip("/")
        self.api_key = (api_key or "").strip()
        self.is_active = is_active
        self.extra_config = extra_config or {}

    @property
    def is_configured(self) -> bool:
        return bool(self.is_active and self.api_url and self.api_key)

    def _unavailable_result(self, reason: str = "API provayder sozlanmagan yoki vaqtincha mavjud emas.") -> ProviderResult:
        return ProviderResult(
            success=False,
            unavailable=True,
            provider_status="unavailable",
            message=reason,
        )

    @abstractmethod
    async def place_order(
        self,
        service_id: str,
        target: str,
        quantity: int,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProviderResult:
        """Submit an order to the external provider API."""

    @abstractmethod
    async def check_status(self, external_order_id: str) -> ProviderResult:
        """Check live order status from the external provider API."""

    @abstractmethod
    async def health_check(self) -> ProviderResult:
        """Check provider connectivity and API key validity."""

    async def get_services(self) -> List[ProviderServiceItem]:
        """Optional: fetch services list from provider."""
        return []
