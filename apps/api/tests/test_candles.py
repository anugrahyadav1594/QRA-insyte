"""Unit and boundary tests for Level 1 OHLC validation and single-candle metrics."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.level1.candles import compute_candle_metrics, validate_ohlc_bar
from app.domain.level1.contracts import CandleDirection, OHLCBar


def _bar(
    *,
    timestamp: str = "2026-01-15T09:15:00Z",
    open_price: str = "100.00",
    high_price: str = "110.00",
    low_price: str = "95.00",
    close_price: str = "106.00",
    volume: str | None = "1500",
) -> OHLCBar:
    return OHLCBar(
        timestamp=timestamp,
        open=Decimal(open_price),
        high=Decimal(high_price),
        low=Decimal(low_price),
        close=Decimal(close_price),
        volume=Decimal(volume) if volume is not None else None,
    )


def test_valid_bullish_candle_metrics() -> None:
    """Bullish candle computes exact Decimal body, range, wicks, and direction."""
    bar = _bar(
        open_price="100.10",
        high_price="110.55",
        low_price="95.05",
        close_price="100.30",
        volume="2500",
    )

    metrics = compute_candle_metrics(bar)

    assert metrics.body == Decimal("0.20")
    assert metrics.range == Decimal("15.50")
    assert metrics.upper_wick == Decimal("10.25")
    assert metrics.lower_wick == Decimal("5.05")
    assert metrics.direction == CandleDirection.BULLISH
    assert metrics.upper_wick + metrics.body + metrics.lower_wick == metrics.range


def test_valid_bearish_candle_without_volume() -> None:
    """Bearish candle works with optional volume omitted and computes exact wicks."""
    bar = _bar(
        open_price="106.00",
        high_price="108.25",
        low_price="98.50",
        close_price="100.00",
        volume=None,
    )

    metrics = compute_candle_metrics(bar)

    assert metrics.body == Decimal("6.00")
    assert metrics.range == Decimal("9.75")
    assert metrics.upper_wick == Decimal("2.25")
    assert metrics.lower_wick == Decimal("1.50")
    assert metrics.direction == CandleDirection.BEARISH
    assert metrics.upper_wick + metrics.body + metrics.lower_wick == metrics.range


def test_equal_open_and_close_is_neutral() -> None:
    """Equal open and close yields zero body and neutral direction while preserving wicks."""
    bar = _bar(
        open_price="100.00",
        high_price="105.00",
        low_price="97.00",
        close_price="100.00",
    )

    metrics = compute_candle_metrics(bar)

    assert metrics.body == Decimal("0.00")
    assert metrics.range == Decimal("8.00")
    assert metrics.upper_wick == Decimal("5.00")
    assert metrics.lower_wick == Decimal("3.00")
    assert metrics.direction == CandleDirection.NEUTRAL


def test_zero_range_flat_candle_is_valid() -> None:
    """Zero-range candle (O == H == L == C) is valid with all zero lengths."""
    bar = _bar(
        open_price="100.00",
        high_price="100.00",
        low_price="100.00",
        close_price="100.00",
        volume="0",
    )

    validated = validate_ohlc_bar(bar)
    metrics = compute_candle_metrics(validated)

    assert metrics.body == Decimal("0.00")
    assert metrics.range == Decimal("0.00")
    assert metrics.upper_wick == Decimal("0.00")
    assert metrics.lower_wick == Decimal("0.00")
    assert metrics.direction == CandleDirection.NEUTRAL


@pytest.mark.parametrize(
    ("kwargs", "expected_error"),
    [
        ({"high_price": "99.00"}, "high < max"),
        ({"open_price": "100.00", "close_price": "105.00", "high_price": "104.00"}, "high < max"),
        ({"open_price": "100.00", "close_price": "105.00", "low_price": "101.00"}, "low > min"),
        ({"open_price": "105.00", "close_price": "100.00", "low_price": "101.00"}, "low > min"),
        ({"high_price": "94.00", "low_price": "95.00"}, "high < low"),
        ({"volume": "-1"}, "non-negative"),
        ({"timestamp": "   "}, "timestamp"),
    ],
)
def test_malformed_bounds_and_metadata_rejected(
    kwargs: dict[str, str],
    expected_error: str,
) -> None:
    """Malformed OHLC bounds, negative volume, and blank timestamps raise ValueError."""
    bar = _bar(**kwargs)

    with pytest.raises(ValueError, match=expected_error):
        validate_ohlc_bar(bar)
    with pytest.raises(ValueError, match=expected_error):
        compute_candle_metrics(bar)


@pytest.mark.parametrize(
    "field_name",
    ["open", "high", "low", "close", "volume"],
)
@pytest.mark.parametrize(
    "bad_value",
    [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")],
)
def test_non_finite_values_rejected(field_name: str, bad_value: Decimal) -> None:
    """NaN and +/-Infinity in any numeric field are rejected."""
    valid_bar = _bar()
    corrupted = valid_bar.model_copy(update={field_name: bad_value})

    with pytest.raises(ValueError, match="must be finite"):
        validate_ohlc_bar(corrupted)
    with pytest.raises(ValueError, match="must be finite"):
        compute_candle_metrics(corrupted)


@pytest.mark.parametrize(
    "missing_field",
    ["timestamp", "open", "high", "low", "close"],
)
def test_missing_required_fields_rejected(missing_field: str) -> None:
    """Missing required OHLC fields fail Pydantic validation."""
    payload: dict[str, str] = {
        "timestamp": "2026-01-15T09:15:00Z",
        "open": "100.00",
        "high": "110.00",
        "low": "95.00",
        "close": "106.00",
    }
    del payload[missing_field]

    with pytest.raises(ValidationError):
        OHLCBar.model_validate(payload)
