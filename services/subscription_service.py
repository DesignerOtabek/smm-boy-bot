from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from aiogram import Bot
from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import RequiredChannel
from services.admin_service import get_setting_value

logger = logging.getLogger(__name__)


async def list_required_channels(session: AsyncSession, active_only: bool = False) -> List[RequiredChannel]:
    stmt = select(RequiredChannel)
    if active_only:
        stmt = stmt.where(RequiredChannel.is_active.is_(True))
    stmt = stmt.order_by(asc(RequiredChannel.id))
    return list((await session.scalars(stmt)).all())


async def add_required_channel(
    session: AsyncSession,
    chat_identifier: str,
    title: Optional[str] = None,
    invite_url: Optional[str] = None,
) -> Tuple[bool, Optional[RequiredChannel], str]:
    raw_id = (chat_identifier or "").strip()
    if not raw_id:
        return False, None, "❌ Kanal yoki guruh identifikatori bo'sh bo'lishi mumkin emas."

    if not raw_id.startswith("@") and not raw_id.lstrip("-").isdigit():
        if raw_id.startswith("https://t.me/") and not raw_id.startswith("https://t.me/+"):
            uname = raw_id.split("https://t.me/", 1)[1].strip("/").split("/")[0]
            raw_id = f"@{uname}"
        else:
            raw_id = f"@{raw_id}"

    existing = await session.scalar(select(RequiredChannel).where(RequiredChannel.chat_identifier == raw_id))
    if existing:
        return False, existing, "ℹ️ Ushbu kanal/guruh ro'yxatda allaqachon mavjud."

    clean_title = (title or "").strip() or f"📢 {raw_id}"
    if invite_url and invite_url.strip().startswith("http"):
        clean_url = invite_url.strip()
    elif raw_id.startswith("@"):
        clean_url = f"https://t.me/{raw_id.lstrip('@')}"
    else:
        return False, None, "❌ Yopiq kanal ID (-100...) uchun taklif havolasini (https://t.me/+...) ham kiriting."

    ch = RequiredChannel(
        chat_identifier=raw_id,
        title=clean_title[:128],
        invite_url=clean_url[:255],
        is_active=True,
    )
    session.add(ch)
    await session.flush()
    return True, ch, f"✅ Qo'shildi: {ch.title}"


async def toggle_required_channel(session: AsyncSession, channel_id: int) -> Optional[RequiredChannel]:
    ch = await session.get(RequiredChannel, channel_id)
    if not ch:
        return None
    ch.is_active = not ch.is_active
    await session.flush()
    return ch


async def delete_required_channel(session: AsyncSession, channel_id: int) -> bool:
    ch = await session.get(RequiredChannel, channel_id)
    if not ch:
        return False
    await session.delete(ch)
    await session.flush()
    return True


async def get_unsubscribed_channels(
    bot: Optional[Bot],
    session: AsyncSession,
    user_telegram_id: int,
) -> List[RequiredChannel]:
    """
    Check all active mandatory channels/groups for a user.
    If bot lacks admin rights in a channel (Telegram error), logs warning without falsely locking users.
    """
    enabled = (await get_setting_value(session, "force_subscribe", "true")).lower() == "true"
    if not enabled or bot is None:
        return []

    channels = await list_required_channels(session, active_only=True)
    if not channels:
        return []

    missing: List[RequiredChannel] = []
    for ch in channels:
        try:
            member = await bot.get_chat_member(chat_id=ch.chat_identifier, user_id=user_telegram_id)
            status = getattr(member, "status", None)
            # In Aiogram 3, member.status can be an Enum or str
            status_val = status.value if hasattr(status, "value") else str(status)
            if status_val in {"left", "kicked"}:
                missing.append(ch)
        except Exception as exc:
            logger.warning("Cannot check subscription for %s (ensure bot is admin there): %s", ch.chat_identifier, exc)
    return missing


async def check_bot_admin_in_channel(bot: Bot, chat_identifier: str) -> Tuple[bool, str]:
    """Verify whether the bot itself has admin rights in the target channel/group."""
    try:
        me = await bot.get_chat_member(chat_id=chat_identifier, user_id=bot.id)
        st = getattr(me, "status", None)
        st_val = st.value if hasattr(st, "value") else str(st)
        if st_val in {"administrator", "creator"}:
            return True, "🟢 Bot admin (tekshiruv faol)"
        return False, "🔴 Bot admin emas! Botni admin qiling"
    except Exception as exc:
        return False, f"🔴 Tekshirib bo'lmadi (Botni admin qiling): {exc}"
