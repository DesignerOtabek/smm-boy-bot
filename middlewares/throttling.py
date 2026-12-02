from __future__ import annotations

import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class ThrottlingMiddleware(BaseMiddleware):
    """Simple per-user rate limiter to protect against spam and rapid double-taps."""

    def __init__(self, rate_limit_seconds: float = 0.45):
        self.rate_limit = rate_limit_seconds
        self._last_seen: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        # Never drop official Telegram payment callbacks
        if isinstance(event, Message) and event.successful_payment is not None:
            return await handler(event, data)

        tg_user = data.get("event_from_user")
        if tg_user is not None:
            now = time.monotonic()
            prev = self._last_seen.get(tg_user.id, 0.0)
            if (now - prev) < self.rate_limit:
                if isinstance(event, CallbackQuery):
                    await event.answer("⏳ Biroz kuting...", show_alert=False)
                return None
            self._last_seen[tg_user.id] = now

        return await handler(event, data)
