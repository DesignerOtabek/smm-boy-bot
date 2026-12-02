from __future__ import annotations

from typing import Optional

from database.models import ProviderConfig

from .base import BaseProvider
from .digital_provider import DigitalProductProvider, GameTopUpProvider
from .fragment_provider import FragmentProvider
from .smm_provider import SmmPanelProvider

PROVIDER_CLASS_MAP = {
    "smm": SmmPanelProvider,
    "digital": DigitalProductProvider,
    "game_topup": GameTopUpProvider,
    "telegram_goods": FragmentProvider,
}


def build_provider_client(config: Optional[ProviderConfig]) -> BaseProvider:
    """Instantiate the appropriate provider adapter from a ProviderConfig row."""
    if config is None:
        return FragmentProvider(api_url="", api_key="", is_active=False)

    cls = PROVIDER_CLASS_MAP.get(config.provider_type, FragmentProvider)
    return cls(
        api_url=config.api_url,
        api_key=config.api_key,
        is_active=config.is_active,
        extra_config=config.extra_config or {},
    )
