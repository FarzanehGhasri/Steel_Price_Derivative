"""Data providers return named JSON documents; they do not access the database."""
from dataclasses import dataclass
from collections.abc import Callable, Set
from datetime import date, datetime
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import requests

from .observations import InvalidPayload, Observation, history_rows, parse_tgju_history


@dataclass(frozen=True)
class Resource:
    name: str
    url: str
    table_name: str


class Provider(Protocol):
    name: str
    resources: tuple[Resource, ...]

    def fetch(self, resource: Resource) -> Any: ...

    def parse(self, payload: Any, existing_dates: Set[date]) -> tuple[Observation, ...]: ...


class TgjuProvider:
    name = "tgju"
    resources = tuple(Resource(
        name=name,
        url="https://api.tgju.org/v1/market/indicator/summary-table-data/" + slug,
        table_name=f"tgju_{name}",
    ) for name, slug in (
        ("oil", "energy-crude-oil"),
        ("zinc", "base_global_zinc"),
        ("tin", "base_global_tin"),
        ("gas", "energy-natural-gas"),
        ("dollar", "price_dollar_rl"),
    ))

    def __init__(self, session: requests.Session,
                 *, market_date: Callable[[], date] | None = None):
        self.session = session
        self.market_date = market_date or self._tehran_date

    @staticmethod
    def _tehran_date() -> date:
        return datetime.now(ZoneInfo("Asia/Tehran")).date()

    def fetch(self, resource: Resource) -> Any:
        response = self.session.get(resource.url, timeout=(5, 30))
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError:
            raise InvalidPayload("TGJU returned invalid JSON") from None
        rows = history_rows(data)
        reported = data.get("recordsFiltered")
        if reported is None:
            reported = data.get("recordsTotal")
        if reported is not None:
            if isinstance(reported, bool) or not isinstance(reported, int) or reported < 0:
                raise InvalidPayload("TGJU reported an invalid history row count")
            if reported != len(rows):
                raise InvalidPayload(
                    f"TGJU returned {len(rows)} history rows but reported {reported}; "
                    "pagination or filtering must be verified before claiming a complete import"
                )
        return data

    def parse(self, payload: Any, existing_dates: Set[date]) -> tuple[Observation, ...]:
        return parse_tgju_history(payload, existing_dates, before=self.market_date())
