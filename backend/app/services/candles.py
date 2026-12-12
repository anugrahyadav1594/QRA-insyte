"""Structural validation for local OHLCV files. This never approves content."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

MAX_BYTES = 4 * 1024 * 1024
MAX_CANDLES = 20_000
TIMEFRAMES = dict(zip(("1m", "5m", "15m", "30m", "1h", "4h", "1d"), (1, 5, 15, 30, 60, 240, 1440)))
FIELDS = ("timestamp", "open", "high", "low", "close", "volume")
TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


class CatalogError(ValueError):
    """A catalog operation failed. Messages do not contain content values."""


@dataclass(frozen=True)
class CandleGap:
    previous: datetime
    following: datetime


# An approved calendar must account for the instrument, session and bar policy.
# True confirms that this exact pair of candle starts is expected.
ExpectedGap = Callable[[CandleGap], bool]


@dataclass(frozen=True)
class CandleValidation:
    candles: list[dict[str, str]]
    unexpected_gaps: tuple[CandleGap, ...]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogError("Duplicate JSON field")
        result[key] = value
    return result


def validate_json(payload: bytes, timeframe: str, *, expected_gap: ExpectedGap | None = None) -> CandleValidation:
    if not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
        raise CatalogError("Candle JSON must be bytes and at most 4 MiB")
    try:
        rows = json.loads(payload.decode("utf-8"), parse_float=Decimal, parse_int=Decimal,
                          object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError, InvalidOperation):
        raise CatalogError("Malformed candle JSON") from None
    return validate_candles(rows, timeframe, expected_gap=expected_gap)


def read_candle_file(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read(MAX_BYTES + 1)
    except OSError:
        raise CatalogError("Could not read local candle file") from None


def _number(value: object, row: int, field: str) -> Decimal:
    if isinstance(value, str) and len(value) <= 64 and NUMBER.fullmatch(value):
        try:
            value = Decimal(value)
        except InvalidOperation:
            raise CatalogError(f"Candle {row}: invalid {field} value") from None
    if type(value) is int:
        value = Decimal(value)
    if (not isinstance(value, Decimal) or not value.is_finite()
            or value.adjusted() >= 18 or value.as_tuple().exponent < -18):
        raise CatalogError(f"Candle {row}: invalid {field} value")
    return value


def validate_candles(rows: object, timeframe: str, *, expected_gap: ExpectedGap | None = None) -> CandleValidation:
    if not isinstance(timeframe, str) or timeframe not in TIMEFRAMES:
        raise CatalogError("Unsupported candle timeframe")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CANDLES:
        raise CatalogError("Expected a candle array with 1 to 20,000 rows")
    step = timedelta(minutes=TIMEFRAMES[timeframe])
    previous = None
    candles, gaps = [], []
    for row, raw in enumerate(rows, 1):
        if not isinstance(raw, dict) or raw.keys() != set(FIELDS):
            raise CatalogError(f"Candle {row}: expected exactly the six OHLCV fields")
        value = raw["timestamp"]
        try:
            if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
                raise ValueError
            timestamp = datetime.fromisoformat(value).astimezone(timezone.utc)
        except (ValueError, OverflowError):
            raise CatalogError(f"Candle {row}: invalid timestamp; UTC offset required") from None
        if previous is not None:
            if timestamp <= previous:
                raise CatalogError(f"Candle {row}: timestamps must increase without duplicates")
            if timestamp - previous != step:
                gap = CandleGap(previous, timestamp)
                if expected_gap is None or expected_gap(gap) is not True:
                    gaps.append(gap)
        previous = timestamp
        opening, high, low, close, volume = (_number(raw[field], row, field) for field in FIELDS[1:])
        if min(opening, high, low, close) <= 0 or volume < 0:
            raise CatalogError(f"Candle {row}: prices must be positive and volume non-negative")
        if high < max(opening, close, low) or low > min(opening, close, high):
            raise CatalogError(f"Candle {row}: invalid OHLC bounds")
        candles.append({"timestamp": timestamp.isoformat().replace("+00:00", "Z"),
                        **{field: format(number, "f") for field, number in
                           zip(FIELDS[1:], (opening, high, low, close, volume))}})
    return CandleValidation(candles, tuple(gaps))
