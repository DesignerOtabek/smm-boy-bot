from __future__ import annotations

import re
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

HUMO_CARD_PATH = Path(__file__).resolve().parent.parent / "assets" / "humo_card.png"
_TG_EMOJI_RE = re.compile(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", re.DOTALL)


def _is_button_feature_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in ("custom_emoji", "document_invalid", "entity_text_invalid", "button_", "icon_custom_emoji", "tg-emoji")
    )


def _strip_tg_emojis(text: str) -> str:
    """Fallback <tg-emoji> tags to their inner Unicode characters."""
    return _TG_EMOJI_RE.sub(r"\1", text)


def _strip_button_icons(markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    """Return a copy of InlineKeyboardMarkup without icon_custom_emoji_id for safe fallback."""
    if not markup or not getattr(markup, "inline_keyboard", None):
        return markup
    clean_rows: list[list[InlineKeyboardButton]] = []
    for row in markup.inline_keyboard:
        clean_row: list[InlineKeyboardButton] = []
        for btn in row:
            data = btn.model_dump(exclude_none=True)
            data.pop("icon_custom_emoji_id", None)
            clean_row.append(InlineKeyboardButton(**data))
        clean_rows.append(clean_row)
    return InlineKeyboardMarkup(inline_keyboard=clean_rows)


async def send_humo_payment_card(
    bot: Bot,
    chat_id: int,
    caption: str,
    reply_markup: InlineKeyboardMarkup,
) -> None:
    """Send the branded HUMO gold card image with PRO payment instructions."""
    if HUMO_CARD_PATH.exists():
        try:
            await bot.send_photo(
                chat_id=chat_id,
                photo=FSInputFile(HUMO_CARD_PATH),
                caption=caption,
                parse_mode="HTML",
                reply_markup=reply_markup,
            )
            return
        except TelegramBadRequest as exc:
            if _is_button_feature_error(exc):
                await bot.send_photo(
                    chat_id=chat_id,
                    photo=FSInputFile(HUMO_CARD_PATH),
                    caption=_strip_tg_emojis(caption),
                    parse_mode="HTML",
                    reply_markup=_strip_button_icons(reply_markup),
                )
                return
            raise
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=caption,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )
    except TelegramBadRequest as exc:
        if _is_button_feature_error(exc):
            await bot.send_message(
                chat_id=chat_id,
                text=_strip_tg_emojis(caption),
                parse_mode="HTML",
                reply_markup=_strip_button_icons(reply_markup),
            )
            return
        raise


async def edit_or_answer(
    event: CallbackQuery | Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Safely edit callback message or send a new message with custom-emoji fallback."""
    if isinstance(event, CallbackQuery) and event.message:
        markup = reply_markup
        payload_text = text
        try:
            await event.message.edit_text(
                text=payload_text,
                parse_mode="HTML",
                reply_markup=markup,
                disable_web_page_preview=True,
            )
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
            if _is_button_feature_error(exc):
                markup = _strip_button_icons(reply_markup)
                payload_text = _strip_tg_emojis(text)
                try:
                    await event.message.edit_text(
                        text=payload_text,
                        parse_mode="HTML",
                        reply_markup=markup,
                        disable_web_page_preview=True,
                    )
                    return
                except TelegramBadRequest as inner:
                    if "message is not modified" in str(inner).lower():
                        return
        try:
            await event.message.answer(
                text=payload_text,
                parse_mode="HTML",
                reply_markup=markup,
                disable_web_page_preview=True,
            )
        except TelegramBadRequest as exc:
            if _is_button_feature_error(exc):
                await event.message.answer(
                    text=_strip_tg_emojis(payload_text),
                    parse_mode="HTML",
                    reply_markup=_strip_button_icons(markup),
                    disable_web_page_preview=True,
                )
            else:
                raise
    elif isinstance(event, Message):
        try:
            await event.answer(
                text=text,
                parse_mode="HTML",
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        except TelegramBadRequest as exc:
            if _is_button_feature_error(exc):
                await event.answer(
                    text=_strip_tg_emojis(text),
                    parse_mode="HTML",
                    reply_markup=_strip_button_icons(reply_markup),
                    disable_web_page_preview=True,
                )
            else:
                raise
