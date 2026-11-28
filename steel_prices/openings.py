"""Capture a provider-declared dollar opening, independently of wall-clock hour."""
import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

import requests

from .observations import InvalidPayload, parse_price

logger = logging.getLogger(__name__)
TEHRAN = ZoneInfo("Asia/Tehran")


class OpeningNotReady(Exception):
    """No date-verified opening is available yet; a later poll can try again."""


@dataclass(frozen=True)
class MarketOpening:
    market_date: date
    opening_price: Decimal
    source_quote_at: datetime
    evidence: dict[str, Any]


class OpeningSource(Protocol):
    def fetch(self, market_date: date) -> MarketOpening: ...


class OpeningStore(Protocol):
    def exists(self, market_date: date) -> bool: ...

    def save(self, opening: MarketOpening) -> int: ...


class _Cell(HTMLParser):
    def __init__(self, value: str):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.links = []
        self.feed(value)

    def handle_data(self, data):
        self.text.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for name, value in attrs if name == "href" and value)

    @property
    def value(self) -> str:
        return "".join(self.text).strip()


def _clock(value: Any) -> str:
    if not isinstance(value, str):
        raise InvalidPayload("Invalid quote time")
    translation = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    text = value.translate(translation).replace("\u200e", "").replace("\u200f", "").strip()
    try:
        return datetime.strptime(text, "%H:%M:%S").strftime("%H:%M:%S")
    except ValueError:
        raise InvalidPayload("Invalid quote time") from None


def parse_dollar_opening(live: Any, market: Any, market_date: date) -> MarketOpening:
    """Date-match an explicit opening against a dated quote; never use last price.

    The list endpoint supplies opening but no date. Require its current-price/time
    pair to match the dated live feed exactly. Cached mismatches remain pending.
    source_quote_at identifies the matching quote, NOT the opening event's time.
    """
    try:
        quote = live["current"]["price_dollar_rl"]
        quote_at = datetime.strptime(quote["ts"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TEHRAN)
    except (KeyError, TypeError, ValueError):
        raise InvalidPayload("Dated live dollar quote is missing or malformed") from None
    if quote_at.date() != market_date:
        raise OpeningNotReady("The live dollar quote does not belong to the current Tehran date")
    if _clock(quote.get("t_en")) != quote_at.strftime("%H:%M:%S"):
        raise InvalidPayload("Live quote timestamp and clock disagree")
    if (not isinstance(market, dict) or market.get("error") or market.get("errors")
            or not isinstance(market.get("data"), list)):
        raise InvalidPayload("Unexpected TGJU market-list response")
    candidates = []
    for row in market["data"]:
        if not isinstance(row, list) or len(row) < 8 or not isinstance(row[0], str):
            continue
        links = _Cell(row[0]).links
        if any(urlsplit(urljoin("https://www.tgju.org/", link)).path.rstrip("/")
               == "/profile/price_dollar_rl" for link in links):
            candidates.append(row)
    if not candidates:
        raise OpeningNotReady("The market-list response has no dollar opening row")
    if len(candidates) != 1:
        raise InvalidPayload("Multiple dollar opening rows were returned")
    row = candidates[0]
    if any(not isinstance(row[index], str) for index in (1, 2, 7)):
        raise InvalidPayload("Unexpected dollar opening fields")
    row_price = parse_price(_Cell(row[1]).value)
    live_price = parse_price(quote.get("p"))
    row_time = _clock(_Cell(row[2]).value)
    if row_price is None or live_price is None or row_price != live_price or row_time != _clock(quote["t_en"]):
        raise OpeningNotReady("Opening response and dated live quote are not synchronized yet")
    opening_price = parse_price(_Cell(row[7]).value)
    if opening_price is None or opening_price <= 0:
        raise OpeningNotReady("No positive provider-declared opening price is available yet")
    return MarketOpening(market_date, opening_price, quote_at, {
        "dated_quote": quote, "market_row": row,
        "date_verification": "exact_current_price_and_time_match",
        "opening_field_index": 7,
    })


class TgjuDollarOpeningSource:
    # Both URLs and column positions were observed in TGJU's own frontend.
    live_url = "https://call2.tgju.org/ajax.json"
    market_url = "https://api.tgju.org/v1/market/list-data"

    def __init__(self, session: requests.Session):
        self.session = session

    def fetch(self, market_date: date) -> MarketOpening:
        response = self.session.get(self.live_url, params={"rev": uuid4().hex},
                                    headers={"Cache-Control": "no-cache"}, timeout=(5, 30))
        response.raise_for_status()
        live = response.json()
        # Before opening, the feed commonly still carries yesterday's quote.
        try:
            quote_day = datetime.strptime(live["current"]["price_dollar_rl"]["ts"],
                                          "%Y-%m-%d %H:%M:%S").date()
        except (KeyError, TypeError, ValueError):
            raise InvalidPayload("Dated live dollar quote is missing or malformed") from None
        if quote_day != market_date:
            raise OpeningNotReady("No dated dollar quote for the current Tehran date yet")
        response = self.session.get(self.market_url, params={
            "category_ids": "28070", "extra_data": "1", "lang": "fa", "_": uuid4().hex,
        }, headers={"Cache-Control": "no-cache"}, timeout=(5, 30))
        response.raise_for_status()
        opening = parse_dollar_opening(live, response.json(), market_date)
        opening.evidence.update({"live_url": self.live_url, "market_url": self.market_url})
        return opening


def collect_dollar_opening(source: OpeningSource, store: OpeningStore, market_date: date) -> int:
    if store.exists(market_date):
        logger.info("Dollar opening already recorded for %s; no API request needed", market_date)
        return 0
    try:
        opening = source.fetch(market_date)
    except OpeningNotReady as exc:
        logger.info("Dollar opening pending for %s: %s", market_date, exc)
        return 0
    if opening.market_date != market_date:
        raise InvalidPayload("Opening source returned a different market date")
    count = store.save(opening)
    logger.info("Dollar opening %s: price=%s IRR, inserted=%s",
                opening.market_date, opening.opening_price, count)
    return count
