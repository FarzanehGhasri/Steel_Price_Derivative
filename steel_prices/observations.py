"""Parse the TGJU eight-column history format without float rounding."""
from collections.abc import Set
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


class InvalidPayload(ValueError):
    """A response does not satisfy the provider's data contract."""


def payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Observation:
    observed_on: date
    jalali_date: str
    open: Decimal | None
    low: Decimal | None
    high: Decimal | None
    close: Decimal | None
    row_sha256: str
    ohlc_valid: bool


def history_rows(payload: Any) -> list:
    if not isinstance(payload, dict) or payload.get("error") or payload.get("errors"):
        raise InvalidPayload("Expected a TGJU history response without error fields")
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise InvalidPayload("TGJU history data must be a non-empty array")
    if any(not isinstance(row, list) or len(row) != 8 for row in rows):
        raise InvalidPayload("Expected eight columns in each TGJU history row")
    return rows


def parse_price(value: Any) -> Decimal | None:
    if value is None or (isinstance(value, str) and value.strip() in ("", "-", "--")):
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise InvalidPayload("Price must be numeric or an explicit missing marker")
    text = str(value).replace("\u066c", ",").strip()
    if isinstance(value, str) and not re.fullmatch(
        r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", text,
    ):
        raise InvalidPayload("Invalid numeric price format")
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise InvalidPayload("Invalid numeric price") from None
    if not number.is_finite():
        raise InvalidPayload("Non-finite prices are not supported")
    return number


def parse_tgju_history(payload: Any,
                       existing_dates: Set[date] = frozenset(),
                       *, before: date | None = None) -> tuple[Observation, ...]:
    """Parse missing daily rows; existing dates are immutable in append mode.

    This includes late-arriving dates earlier than the newest stored date.
    Oil's layout is verified from a real response. Other TGJU resources must
    satisfy the same structural/date/numeric checks at runtime.
    """
    observations = []
    dates = set()
    for index, row in enumerate(history_rows(payload), start=1):
        try:
            observed_on = datetime.strptime(row[6], "%Y/%m/%d").date()
            if observed_on in dates:
                raise InvalidPayload("Duplicate market date in response")
            dates.add(observed_on)
            if before is not None and observed_on >= before:
                continue
            if observed_on in existing_dates:
                continue
            # Preserve the source's Jalali text; do not treat it as Gregorian.
            if not isinstance(row[7], str) or not re.fullmatch(
                r"\d{4}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12]\d|3[01])", row[7],
            ):
                raise InvalidPayload("Invalid Jalali date text")
            opening, low, high, close = (parse_price(value) for value in row[:4])
            valid = (None not in (opening, low, high, close)
                     and low <= opening <= high and low <= close <= high)
            observations.append(Observation(observed_on, row[7], opening, low,
                                            high, close, payload_hash(row), valid))
        except (TypeError, ValueError) as exc:
            raise InvalidPayload(f"TGJU history row {index}: {exc}") from None
    return tuple(observations)
