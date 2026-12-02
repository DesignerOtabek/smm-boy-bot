from __future__ import annotations

import html
from datetime import datetime
from decimal import Decimal
from typing import Union

BRAND_HEADER = "⚡ <b>SMM BOY</b>"
DIVIDER = "───────────────"

CUSTOM_EMOJI_IDS: dict[str, str] = {
    "bolt": "5431449001532594346",
    "diamond": "5471952986970267163",
    "tg": "5206208353751024833",
    "ig": "5206383450977750405",
    "tt": "5206421491503088521",
    "yt": "5206230030450975877",
    "uz": "5449829434334912605",
    "star": "5435957248314579621",
    "gift": "5199749070830197566",
    "money": "5375296873982604963",
    "rocket": "5445284980978621387",
    "user": "5373012449597335010",
    "people": "5372926953978341366",
    "ticket": "5377599075237502153",
    "handshake": "5357080225463149588",
    "crown": "5467406098367521267",
    "bot": "5372981976804366741",
    "ok": "5427009714745517609",
    "cancel": "5465665476971471368",
    "home": "5465226866321268133",
    "edit": "5334673106202010226",
    "note": "5334882760735598374",
    "chat": "5465300082628763143",
    "share": "5433614747381538714",
    "eyes": "5424885441100782420",
    "heart": "5449505950283078474",
    "fire": "5420315771991497307",
    "search": "5188311512791393083",
    "back": "5436221736695645909",
    "history": "5436270896891315022",
    "trash": "5435904841123647011",
    "warn": "5436195846632785434",
    "recycle": "5436069514464741008",
    "lock": "5472308992514464048",
    "key": "5330115548900501467",
    "broadcast": "5469903029144657419",
    "stats": "5431577498364158238",
    "plus": "5226945370684140473",
    "minus": "5229113891081956317",
    "refresh": "5264727218734524899",
    "chart": "5373001317042101552",
    "phone": "5465169893580086142",
    "clock": "5413704112220949842",
    "hourglass": "5451732530048802485",
    "bell": "5242628160297641831",
    "celebrate": "5436040291507247633",
    "briefcase": "5359785904535774578",
    "folders": "5431736674147114227",
    "gift_heart": "5465263910414195580",
    "gift_bear": "5397915559037785261",
    "gift_box": "5199749070830197566",
    "gift_rose": "5440911110838425969",
    "gift_cake": "5370999492914976897",
    "gift_bouquet": "5190661263629243818",
    "gift_rocket": "5445284980978621387",
    "gift_champagne": "5370900768796711127",
    "gift_ribbon": "5375152498656961898",
    "gift_tree": "5449857802593901902",
    "gift_trophy": "5409008750893734809",
    "gift_ring": "5402100905883488232",
    "gift_diamond": "5471952986970267163",
    "thumbsup": "5469770542288478598",
    "thumbsdown": "5472309400536358507",
}


CUSTOM_EMOJI_FALLBACKS: dict[str, str] = {
    "bolt": "⚡",
    "diamond": "💎",
    "tg": "✈️",
    "ig": "📷",
    "tt": "🎵",
    "yt": "▶️",
    "uz": "🇺🇿",
    "star": "⭐",
    "gift": "🎁",
    "money": "💰",
    "rocket": "🚀",
    "user": "👤",
    "people": "👥",
    "ticket": "🎟",
    "handshake": "🤝",
    "crown": "👑",
    "bot": "🤖",
    "ok": "✅",
    "cancel": "❌",
    "home": "🏠",
    "edit": "✏️",
    "note": "📝",
    "chat": "💬",
    "share": "📤",
    "eyes": "👀",
    "heart": "❤️",
    "fire": "🔥",
    "search": "🔍",
    "back": "↩️",
    "history": "📄",
    "trash": "🗑️",
    "warn": "⚠️",
    "recycle": "♻️",
    "lock": "🔒",
    "key": "🔑",
    "broadcast": "📣",
    "stats": "📊",
    "plus": "➕",
    "minus": "➖",
    "refresh": "🔄",
    "chart": "📈",
    "phone": "📞",
    "clock": "⏰",
    "hourglass": "⏳",
    "bell": "🔔",
    "celebrate": "🎉",
    "briefcase": "💼",
    "folders": "🗂",
    "gift_heart": "💝",
    "gift_bear": "🧸",
    "gift_box": "🎁",
    "gift_rose": "🌹",
    "gift_cake": "🎂",
    "gift_bouquet": "💐",
    "gift_rocket": "🚀",
    "gift_champagne": "🍾",
    "gift_ribbon": "🎀",
    "gift_tree": "🎄",
    "gift_trophy": "🏆",
    "gift_ring": "💍",
    "gift_diamond": "💎",
    "thumbsup": "👍",
    "thumbsdown": "👎",
}


def ce(key: str, fallback: str = "⚡") -> str:
    """Render a Telegram Premium custom emoji in HTML using a guaranteed valid emoji inner char."""
    eid = CUSTOM_EMOJI_IDS.get(key)
    valid_emoji = CUSTOM_EMOJI_FALLBACKS.get(key, "⚡")
    if not eid:
        return html.escape(fallback if fallback not in {"◈", "▸", "•"} else valid_emoji)
    return f'<tg-emoji emoji-id="{eid}">{valid_emoji}</tg-emoji>'


def esc(text: object) -> str:
    """Safely escape user-supplied strings for Telegram HTML parse mode."""
    return html.escape(str(text if text is not None else ""))


def fmt_money(amount: Union[Decimal, int, float, str], currency: str = "UZS") -> str:
    """Format monetary values cleanly in Uzbek style."""
    val = Decimal(str(amount or 0))
    if val == val.to_integral_value():
        num_str = f"{int(val):,}".replace(",", " ")
    else:
        num_str = f"{val:,.2f}".replace(",", " ")
    label = "so'm" if currency.upper() == "UZS" else currency.upper()
    return f"{num_str} {label}"


def fmt_stars(stars: int) -> str:
    """Format Telegram Stars count."""
    return f"⭐ {stars:,} Stars".replace(",", " ")


def fmt_datetime(dt: datetime | None) -> str:
    """Format timestamp cleanly."""
    if dt is None:
        return "—"
    return dt.strftime("%d.%m.%Y  %H:%M")


def section_banner(title: str, subtitle: str = "", icon: str = "diamond") -> str:
    """Render a sleek modern branded header with animated custom emojis and highlighted pill."""
    lines = [f"{ce('bolt', '⚡')} <b>SMM BOY</b>  │  {ce(icon, '💎')} <code>{esc(title)}</code>"]
    if subtitle:
        lines.append(f"<i>✦ {esc(subtitle)}</i>")
    return "\n".join(lines)


def pro_card(*lines: str) -> str:
    """Wrap key details inside Telegram's native styled blockquote card."""
    body = "\n".join(line for line in lines if line is not None and line != "")
    return f"<blockquote>{body}</blockquote>"


ORDER_STATUS_MAP = {
    "Pending": "🟡 Kutilmoqda",
    "Paid": "💠 To'langan",
    "Processing": "⚡ Jarayonda",
    "Completed": "✅ Bajarildi",
    "Cancelled": "✖️ Bekor qilindi",
    "Refunded": "🔄 Qaytarildi",
}

PAYMENT_STATUS_MAP = {
    "Pending": "🟡 Kutilmoqda",
    "AwaitingVerification": "🕵️ Tekshiruvda",
    "Paid": "✅ Tasdiqlangan",
    "Failed": "❌ Rad etilgan",
    "Cancelled": "✖️ Bekor qilingan",
    "Refunded": "🔄 Qaytarilgan",
}


def order_status_badge(status: str) -> str:
    return ORDER_STATUS_MAP.get(status, f"◈ {esc(status)}")


def payment_status_badge(status: str) -> str:
    return PAYMENT_STATUS_MAP.get(status, f"◈ {esc(status)}")
