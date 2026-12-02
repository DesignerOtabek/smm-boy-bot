from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from services.admin_service import is_user_admin


class AdminFilter(BaseFilter):
    """Authorizes only active Admins (from .env ADMIN_IDS or DB admins table)."""

    async def __call__(
        self,
        event: TelegramObject,
        session: AsyncSession,
        settings: Settings,
    ) -> bool:
        user = getattr(event, "from_user", None)
        if user is None:
            return False
        return await is_user_admin(session, settings, user.id)
