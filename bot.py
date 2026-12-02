from __future__ import annotations

import asyncio
import logging
import os

import aiohttp
import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramConflictError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault, ErrorEvent

from config import get_settings
from database import build_engine, build_session_factory, init_db_schema, seed_initial_data
from handlers import setup_routers
from middlewares import AuthAndMaintenanceMiddleware, DbSessionMiddleware, ThrottlingMiddleware
from payments.webhook_server import create_webhook_app
from services.notification_service import NotificationService
from services.smm_sync_service import auto_order_sync_loop
from utils.logger import setup_logging

logger = logging.getLogger(__name__)


def build_dispatcher(session_factory, settings, rate_limit_seconds: float = 0.45) -> Dispatcher:
    """Create and configure the Aiogram Dispatcher with middlewares and routers."""
    dp = Dispatcher(storage=MemoryStorage())

    # Outer middlewares on update so Message, CallbackQuery, PreCheckoutQuery all receive session & auth
    if rate_limit_seconds > 0:
        dp.update.outer_middleware(ThrottlingMiddleware(rate_limit_seconds=rate_limit_seconds))
    dp.update.outer_middleware(DbSessionMiddleware(session_factory=session_factory, settings=settings))
    dp.update.outer_middleware(AuthAndMaintenanceMiddleware())

    dp.include_router(setup_routers())

    @dp.error()
    async def on_error(event: ErrorEvent) -> None:
        logger.exception("Unhandled bot error during update %s: %s", event.update.update_id, event.exception)

    return dp


async def set_bot_commands(bot: Bot, session_factory, settings) -> None:
    user_commands = [
        BotCommand(command="start", description="⚡ Botni ishga tushirish"),
        BotCommand(command="menu", description="🏠 Bosh menyu"),
    ]
    admin_commands = user_commands + [
        BotCommand(command="admin", description="⚙️ Admin Panel"),
        BotCommand(command="myid", description="🆔 Telegram ID"),
    ]
    try:
        await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())
        from sqlalchemy import select
        from database.models import Admin

        async with session_factory() as session:
            db_admins = (await session.scalars(select(Admin.telegram_id).where(Admin.is_active.is_(True)))).all()
        for aid in set(settings.admin_ids) | set(db_admins):
            try:
                await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=aid))
            except Exception as exc:
                logger.warning("Could not set admin commands for %s: %s", aid, exc)
    except Exception as exc:
        logger.warning("Could not set bot commands: %s", exc)


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    if not settings.bot_token or settings.bot_token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.error("BOT_TOKEN .env faylida sozlanmagan! .env.example dan .env yarating.")
        raise SystemExit(1)

    engine = build_engine(settings.database_url)
    session_factory = build_session_factory(engine)

    await init_db_schema(engine)
    async with session_factory() as session:
        await seed_initial_data(session, settings)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher(session_factory, settings)
    await set_bot_commands(bot, session_factory, settings)

    notifier = NotificationService(bot, settings)
    webhook_task: asyncio.Task | None = None
    keepalive_task: asyncio.Task | None = None
    sync_task: asyncio.Task | None = asyncio.create_task(
        auto_order_sync_loop(session_factory, settings, notifier, interval_seconds=45)
    )

    env_port_raw = (os.getenv("PORT") or "").strip()
    http_port = int(env_port_raw) if env_port_raw.isdigit() else settings.webhook_port
    should_start_http = bool(
        env_port_raw
        or settings.is_click_configured
        or settings.is_payme_configured
        or settings.webhook_base_url
    )

    if should_start_http:
        app = create_webhook_app(session_factory, settings, notifier)
        uv_config = uvicorn.Config(
            app=app,
            host=settings.webhook_host,
            port=http_port,
            log_level=settings.log_level.lower(),
        )
        server = uvicorn.Server(uv_config)
        webhook_task = asyncio.create_task(server.serve())
        logger.info("HTTP health/webhook server started on %s:%s", settings.webhook_host, http_port)

    railway_domain = (os.getenv("RAILWAY_PUBLIC_DOMAIN") or "").strip()
    render_url = (os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    keepalive_url = (
        (os.getenv("KEEPALIVE_URL") or "").strip()
        or (f"https://{railway_domain}/health" if railway_domain else "")
        or (f"{render_url}/health" if render_url else "")
        or (f"{settings.webhook_base_url.rstrip('/')}/health" if settings.webhook_base_url else "")
    )
    if keepalive_url:
        interval_sec = max(15, int(os.getenv("KEEPALIVE_INTERVAL_SECONDS", "50") or "50"))

        async def _keep_alive_loop(url: str, delay: int) -> None:
            while True:
                await asyncio.sleep(delay)
                try:
                    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
                        async with http.get(url) as resp:
                            logger.debug("Keep-alive ping %s -> %s", url, resp.status)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.debug("Keep-alive ping skipped: %s", exc)

        keepalive_task = asyncio.create_task(_keep_alive_loop(keepalive_url, interval_sec))
        logger.info("Keep-alive monitor enabled (%ss) -> %s", interval_sec, keepalive_url)

    logger.info("SMM BOY BOT ishga tushdi! (@%s)", settings.bot_username)
    try:
        while True:
            try:
                await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
                break
            except asyncio.CancelledError:
                raise
            except TelegramConflictError as exc:
                logger.warning("Telegram polling conflict (deploy overlap?); retrying in 8s: %s", exc)
                await asyncio.sleep(8)
            except Exception as exc:
                logger.exception("Polling error; reconnecting in 3s: %s", exc)
                await asyncio.sleep(3)
    finally:
        sync_task.cancel()
        if webhook_task:
            webhook_task.cancel()
        if keepalive_task:
            keepalive_task.cancel()
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
