from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, Optional


@dataclass(slots=True)
class PaymentInitResult:
    """Result of initializing a payment request."""

    available: bool
    method: str
    payment_url: Optional[str] = None
    stars_amount: Optional[int] = None
    instructions: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


class PaymentGateway(ABC):
    """Abstract payment gateway interface."""

    method_name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this payment method is properly configured."""

    @abstractmethod
    def create_checkout(
        self,
        payment_code: str,
        amount_uzs: Decimal,
        description: str,
        return_url: Optional[str] = None,
    ) -> PaymentInitResult:
        """Prepare checkout URL, Stars count, or manual instructions."""
