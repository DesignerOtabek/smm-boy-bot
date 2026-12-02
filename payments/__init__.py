from .base import PaymentGateway, PaymentInitResult
from .click import ClickGateway
from .manual import ManualPaymentGateway
from .payme import PaymeGateway
from .stars import TelegramStarsGateway

__all__ = [
    "PaymentGateway",
    "PaymentInitResult",
    "TelegramStarsGateway",
    "ClickGateway",
    "PaymeGateway",
    "ManualPaymentGateway",
]
