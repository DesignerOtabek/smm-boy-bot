from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


def _default_database_url() -> str:
    """Use Railway persistent Volume path if mounted, otherwise local project DB."""
    vol_dir = (os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "").strip()
    if vol_dir:
        db_path = (Path(vol_dir) / "smm_boy_bot.db").as_posix()
        return f"sqlite+aiosqlite:///{db_path}"
    return f"sqlite+aiosqlite:///{(BASE_DIR / 'smm_boy_bot.db').as_posix()}"


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram Bot
    bot_token: str = Field(default="123456:TEST_TOKEN", alias="BOT_TOKEN")
    bot_username: str = Field(default="SmmBoyBot", alias="BOT_USERNAME")
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")

    # Database
    database_url: str = Field(
        default_factory=_default_database_url,
        alias="DATABASE_URL",
    )

    # Currency & Economics
    default_currency: str = Field(default="UZS", alias="DEFAULT_CURRENCY")
    stars_to_uzs_rate: Decimal = Field(default=Decimal("260"), alias="STARS_TO_UZS_RATE")
    min_topup_uzs: Decimal = Field(default=Decimal("1000"), alias="MIN_TOPUP_UZS")

    # Referral System
    referral_bonus_uzs: Decimal = Field(default=Decimal("5000"), alias="REFERRAL_BONUS_UZS")
    referral_percent: Decimal = Field(default=Decimal("5.0"), alias="REFERRAL_PERCENT")
    referral_min_order_uzs: Decimal = Field(default=Decimal("30000"), alias="REFERRAL_MIN_ORDER_UZS")

    # Manual P2P Payment
    manual_payment_card: str = Field(default="", alias="MANUAL_PAYMENT_CARD")
    manual_payment_holder: str = Field(default="E.P 🔖", alias="MANUAL_PAYMENT_HOLDER")
    manual_payment_phone: str = Field(default="+1209", alias="MANUAL_PAYMENT_PHONE")
    manual_payment_note: str = Field(
        default="PAYNET orqali to'lov qilganda, iltimos, komissiya summasini hisobga oling.",
        alias="MANUAL_PAYMENT_NOTE",
    )

    # Telegram Stars
    enable_stars_payment: bool = Field(default=True, alias="ENABLE_STARS_PAYMENT")

    # Click.uz
    click_merchant_id: str = Field(default="", alias="CLICK_MERCHANT_ID")
    click_service_id: str = Field(default="", alias="CLICK_SERVICE_ID")
    click_merchant_user_id: str = Field(default="", alias="CLICK_MERCHANT_USER_ID")
    click_secret_key: str = Field(default="", alias="CLICK_SECRET_KEY")

    # Payme.uz
    payme_merchant_id: str = Field(default="", alias="PAYME_MERCHANT_ID")
    payme_secret_key: str = Field(default="", alias="PAYME_SECRET_KEY")
    payme_test_mode: bool = Field(default=False, alias="PAYME_TEST_MODE")

    # Webhook Server
    webhook_host: str = Field(default="0.0.0.0", alias="WEBHOOK_HOST")
    webhook_port: int = Field(default=8080, alias="WEBHOOK_PORT")
    webhook_base_url: str = Field(default="", alias="WEBHOOK_BASE_URL")

    # External Providers (fallback to DB ProviderConfig)
    smm_api_url: str = Field(default="", alias="SMM_API_URL")
    smm_api_key: str = Field(default="", alias="SMM_API_KEY")
    digital_api_url: str = Field(default="", alias="DIGITAL_API_URL")
    digital_api_key: str = Field(default="", alias="DIGITAL_API_KEY")
    game_api_url: str = Field(default="", alias="GAME_API_URL")
    game_api_key: str = Field(default="", alias="GAME_API_KEY")
    telegram_goods_api_url: str = Field(default="", alias="TELEGRAM_GOODS_API_URL")
    telegram_goods_api_key: str = Field(default="", alias="TELEGRAM_GOODS_API_KEY")

    # Support
    support_username: str = Field(default="smmboy_support", alias="SUPPORT_USERNAME")

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Convert standard postgresql:// URLs to asyncpg dialect automatically."""
        if not value:
            return value
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        return value

    @property
    def admin_ids(self) -> List[int]:
        """Parse comma-separated Telegram admin IDs."""
        ids: List[int] = []
        for raw in self.admin_ids_raw.split(","):
            raw = raw.strip()
            if raw.isdigit():
                ids.append(int(raw))
        return ids

    @property
    def is_click_configured(self) -> bool:
        return bool(
            self.click_merchant_id.strip()
            and self.click_service_id.strip()
            and self.click_secret_key.strip()
        )

    @property
    def is_payme_configured(self) -> bool:
        return bool(self.payme_merchant_id.strip() and self.payme_secret_key.strip())

    @property
    def is_manual_payment_configured(self) -> bool:
        return bool(self.manual_payment_card.strip())


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
