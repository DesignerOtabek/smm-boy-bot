from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional

import aiohttp
from bs4 import BeautifulSoup

from .base import ProviderResult
from .digital_provider import RestOrderProvider

logger = logging.getLogger(__name__)

USERNAME_CLEAN_RE = re.compile(r"^[a-zA-Z0-9_]{4,32}$")
TON_NUM_RE = re.compile(r"([\d,]+(?:\.\d+)?)")


@dataclass(slots=True)
class FragmentLookupResult:
    """Live public Fragment.com lookup result for a Telegram @username."""

    ok: bool
    username: str
    status: str = "Unknown"
    ton_price: Optional[str] = None
    url: str = ""
    message: str = ""


@dataclass(slots=True)
class FragmentMarketItem:
    """Live listing scraped from Fragment.com (NFT gift, username, or +888 number)."""

    item_type: str  # gift, username, number
    title: str
    ton_price: Decimal
    status: str
    url: str


def _parse_ton_decimal(raw: str) -> Optional[Decimal]:
    m = TON_NUM_RE.search((raw or "").replace("\xa0", " "))
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(",", ""))
    except Exception:
        return None


async def check_fragment_username(username: str) -> FragmentLookupResult:
    """Fetch live availability and TON price of a Telegram @username directly from fragment.com."""
    clean = (username or "").strip().lstrip("@").lower()
    if not USERNAME_CLEAN_RE.match(clean):
        return FragmentLookupResult(
            ok=False,
            username=clean,
            message="❌ Username formati noto'g'ri (4-32 ta lotin harf/raqam/`_`).",
        )

    url = f"https://fragment.com/username/{clean}"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; SmmBoyBot/1.0)"}
    timeout = aiohttp.ClientTimeout(total=12)

    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return FragmentLookupResult(
                        ok=False,
                        username=clean,
                        url=url,
                        message=f"⚠️ Fragment javob kodi: HTTP {resp.status}",
                    )
                html = await resp.text()

        soup = BeautifulSoup(html, "html.parser")
        status_el = soup.select_one(".tm-section-header-status")
        status_text = status_el.get_text(" ", strip=True) if status_el else "Unavailable"

        ton_val = None
        val_el = soup.select_one(".tm-section-bid-info .tm-value, .tm-value.icon-ton")
        if val_el:
            ton_val = val_el.get_text(" ", strip=True)

        return FragmentLookupResult(
            ok=True,
            username=clean,
            status=status_text,
            ton_price=ton_val,
            url=url,
            message="Fragment ma'lumoti muvaffaqiyatli olindi.",
        )
    except Exception as exc:
        logger.warning("Fragment lookup failed for %s: %s", clean, exc)
        return FragmentLookupResult(
            ok=False,
            username=clean,
            url=url,
            message=f"⚠️ Fragment bilan bog'lanishda xatolik: {exc}",
        )


async def fetch_fragment_market_items(kind: str = "gifts", limit: int = 8) -> List[FragmentMarketItem]:
    """
    Fetch live active listings directly from Fragment.com.
    kind: 'gifts', 'usernames', or 'numbers'
    """
    if kind == "gifts":
        target_url = "https://fragment.com/gifts?filter=sale&sort=price_asc"
    elif kind == "numbers":
        target_url = "https://fragment.com/numbers?filter=sale&sort=price_asc"
    else:
        target_url = "https://fragment.com/?filter=sale&sort=price_asc"

    headers = {"User-Agent": "Mozilla/5.0 (compatible; SmmBoyBot/1.0)"}
    timeout = aiohttp.ClientTimeout(total=15)
    items: List[FragmentMarketItem] = []

    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(target_url) as resp:
                if resp.status != 200:
                    return []
                html = await resp.text()
    except Exception as exc:
        logger.warning("Fragment market fetch failed (%s): %s", kind, exc)
        return []

    soup = BeautifulSoup(html, "html.parser")

    if kind == "gifts":
        for card in soup.select(".tm-grid-item")[: limit * 2]:
            href = card.get("href") or ""
            name_el = card.select_one(".tm-grid-item-name")
            val_el = card.select_one(".tm-grid-item-value, .tm-value")
            status_el = card.select_one(".tm-grid-item-status")
            title = name_el.get_text(" ", strip=True) if name_el else ""
            if not title:
                # Fallback parse from text chunks
                chunks = [c.strip() for c in card.get_text("|", strip=True).split("|") if c.strip()]
                title = next((c for c in chunks if not c.startswith("#") and "days" not in c.lower()), "NFT Gift")
            ton_price = _parse_ton_decimal(val_el.get_text(" ", strip=True) if val_el else card.get_text(" "))
            if ton_price is None or ton_price <= 0:
                continue
            status = status_el.get_text(" ", strip=True) if status_el else "For sale"
            full_url = f"https://fragment.com{href.split('?')[0]}" if href.startswith("/") else target_url
            items.append(
                FragmentMarketItem(
                    item_type="gift",
                    title=title[:120],
                    ton_price=ton_price,
                    status=status,
                    url=full_url,
                )
            )
            if len(items) >= limit:
                break
        return items

    for row in soup.select("tbody tr")[: limit * 2]:
        link = row.select_one("a[href]")
        cells = row.select(".table-cell-value")
        if not link or len(cells) < 2:
            continue
        title = cells[0].get_text(" ", strip=True)
        ton_price = _parse_ton_decimal(cells[1].get_text(" ", strip=True))
        if ton_price is None or ton_price <= 0:
            continue
        href = link.get("href") or ""
        full_url = f"https://fragment.com{href.split('?')[0]}" if href.startswith("/") else target_url
        items.append(
            FragmentMarketItem(
                item_type="number" if kind == "numbers" else "username",
                title=title[:120],
                ton_price=ton_price,
                status="For sale",
                url=full_url,
            )
        )
        if len(items) >= limit:
            break

    return items


class FragmentProvider(RestOrderProvider):
    """
    Fragment / Telegram Digital Goods auto-fulfillment adapter.
    Supports Fragment Partner / TON Gateway REST APIs (Stars, Premium, Gifts, NFTs).
    Never fakes transactions when API URL or API Key is missing.
    """

    provider_type = "telegram_goods"

    async def place_order(
        self,
        service_id: str,
        target: str,
        quantity: int,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProviderResult:
        if not self.is_configured:
            return self._unavailable_result(
                "Fragment API ulanmagan. Admin paneldan Telegram Goods / Fragment API URL va API Key kiriting."
            )

        clean_target = (target or "").strip().lstrip("@")
        endpoint = f"{self.api_url}/orders"
        if service_id == "tg_stars_auto" and "/v1" in self.api_url:
            endpoint = f"{self.api_url}/stars/buy"

        payload = {
            "service_id": service_id,
            "username": clean_target,
            "target": clean_target,
            "quantity": quantity,
            "metadata": metadata or {},
        }

        timeout = aiohttp.ClientTimeout(total=20)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=self._headers()) as session:
                async with session.post(endpoint, json=payload) as resp:
                    body = await resp.json(content_type=None)
                    order_ref = (
                        body.get("order_id") or body.get("id") or body.get("tx_hash")
                        if isinstance(body, dict)
                        else None
                    )
                    if resp.status in (200, 201) and order_ref:
                        return ProviderResult(
                            success=True,
                            external_order_id=str(order_ref),
                            provider_status=str(body.get("status", "Processing")),
                            message=str(body.get("message", "Fragment API orqali buyurtma yuborildi.")),
                            raw_response=body,
                        )
                    err = (
                        body.get("error") or body.get("message") or f"HTTP {resp.status}"
                        if isinstance(body, dict)
                        else f"HTTP {resp.status}"
                    )
                    return ProviderResult(
                        success=False,
                        provider_status="error",
                        message=str(err),
                        raw_response=body if isinstance(body, dict) else {"raw": str(body)},
                    )
        except Exception as exc:
            logger.exception("FragmentProvider place_order failed")
            return ProviderResult(
                success=False,
                unavailable=True,
                provider_status="connection_error",
                message=f"Fragment API bilan bog'lanish xatosi: {exc}",
            )
