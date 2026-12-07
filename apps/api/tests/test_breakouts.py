"""Unit and boundary tests for Level 1 breakout classification."""

from decimal import Decimal

import pytest

from app.domain.level1.breakouts import (
    BreakoutDirection,
    classify_breakout,
    evaluate_breakout,
)
from app.domain.level1.contracts import (
    BreakoutClassification,
    OHLCBar,
    PriceZone,
    ReasonCode,
)


def _zone(low: str = "100.00", high: str = "105.00") -> PriceZone:
    return PriceZone(low=Decimal(low), high=Decimal(high))


def _bars(ohlc_list: list[tuple[str, str, str, str]]) -> list[OHLCBar]:
    return [
        OHLCBar(
            timestamp=f"2026-01-05T09:{15 + idx:02d}:00Z",
            open=Decimal(open_p),
            high=Decimal(high_p),
            low=Decimal(low_p),
            close=Decimal(close_p),
        )
        for idx, (open_p, high_p, low_p, close_p) in enumerate(ohlc_list)
    ]


def test_wick_only_attempt_upside_and_downside() -> None:
    """Wick piercing beyond zone boundary without closing beyond classifies as ATTEMPT."""
    zone = _zone()
    up_bars = _bars(
        [
            ("101", "104", "100.5", "103"),
            ("103", "107", "102", "104.5"),  # wick above 105, close inside
        ]
    )
    up_eval = evaluate_breakout(up_bars, zone)
    assert up_eval.classification == BreakoutClassification.ATTEMPT
    assert up_eval.direction == BreakoutDirection.UP
    assert up_eval.is_ambiguous is False
    assert up_eval.reason_code == ReasonCode.EXACT_MATCH

    down_bars = _bars(
        [
            ("103", "104", "101", "102"),
            ("102", "103", "98", "100.5"),  # wick below 100, close inside
        ]
    )
    down_eval = evaluate_breakout(down_bars, zone)
    assert down_eval.classification == BreakoutClassification.ATTEMPT
    assert down_eval.direction == BreakoutDirection.DOWN
    assert down_eval.is_ambiguous is False


def test_close_beyond_zone_upside_and_downside() -> None:
    """First close strictly beyond zone boundary classifies as CLOSE_BEYOND_ZONE."""
    zone = _zone()
    up_bars = _bars(
        [
            ("101", "104", "100.5", "103"),
            ("103", "108", "102.5", "107"),  # closes above 105
        ]
    )
    assert classify_breakout(up_bars, zone) == BreakoutClassification.CLOSE_BEYOND_ZONE

    down_bars = _bars(
        [
            ("103", "104", "101", "102"),
            ("102", "103", "97", "98"),  # closes below 100
        ]
    )
    down_eval = evaluate_breakout(down_bars, zone)
    assert down_eval.classification == BreakoutClassification.CLOSE_BEYOND_ZONE
    assert down_eval.direction == BreakoutDirection.DOWN


def test_acceptance_after_consecutive_closes_beyond_zone() -> None:
    """Consecutive closes beyond zone reaching acceptance_closes classify as ACCEPTANCE."""
    zone = _zone()
    up_bars = _bars(
        [
            ("101", "104", "100.5", "103"),
            ("103", "108", "102.5", "107"),  # close 1 above 105
            ("107", "110", "106", "109"),  # close 2 above 105
        ]
    )
    assert classify_breakout(up_bars, zone) == BreakoutClassification.ACCEPTANCE

    # Requiring 3 closes stays CLOSE_BEYOND_ZONE after 2 closes
    assert (
        classify_breakout(up_bars, zone, acceptance_closes=3)
        == BreakoutClassification.CLOSE_BEYOND_ZONE
    )

    down_bars = _bars(
        [
            ("102", "103", "97", "98"),
            ("98", "99", "95", "96"),
        ]
    )
    assert classify_breakout(down_bars, zone) == BreakoutClassification.ACCEPTANCE


def test_retest_holds_broken_zone_boundary() -> None:
    """Pullback touching the broken zone that closes at or beyond boundary is RETEST."""
    zone = _zone()
    up_retest = _bars(
        [
            ("103", "108", "102", "107"),  # breakout close above 105
            ("107", "109", "104", "106"),  # low dips into [100, 105], closes >= 105
        ]
    )
    assert classify_breakout(up_retest, zone) == BreakoutClassification.RETEST

    down_retest = _bars(
        [
            ("102", "103", "97", "98"),  # breakdown close below 100
            ("98", "101", "96", "99"),  # high bounces into [100, 105], closes <= 100
        ]
    )
    assert classify_breakout(down_retest, zone) == BreakoutClassification.RETEST


def test_failed_breakout_closes_back_inside_or_across_zone() -> None:
    """Closing back inside or through the opposite boundary classifies as FAILED_BREAKOUT."""
    zone = _zone()
    up_fail_inside = _bars(
        [
            ("103", "108", "102", "107"),  # close above 105
            ("107", "107.5", "101", "102"),  # closes back inside zone (< 105)
        ]
    )
    assert classify_breakout(up_fail_inside, zone) == BreakoutClassification.FAILED_BREAKOUT

    up_fail_full_reversal = _bars(
        [
            ("103", "108", "102", "107"),
            ("107", "107", "97", "98"),  # reverses below zone.low
            ("98", "103", "97", "102"),  # follow-up remains FAILED_BREAKOUT
        ]
    )
    assert classify_breakout(up_fail_full_reversal, zone) == BreakoutClassification.FAILED_BREAKOUT

    down_fail = _bars(
        [
            ("102", "103", "97", "98"),
            ("98", "103", "97.5", "102"),  # closes back inside (> 100)
        ]
    )
    assert classify_breakout(down_fail, zone) == BreakoutClassification.FAILED_BREAKOUT


def test_ambiguous_and_insufficient_sequences() -> None:
    """Conflicting two-sided breaks are ambiguous; empty/inside sequences lack breakout data."""
    zone = _zone()

    # Single outside bar straddling both zone.high (105) and zone.low (100)
    outside_bar = _bars([("102", "108", "97", "103")])
    outside_eval = evaluate_breakout(outside_bar, zone)
    assert outside_eval.classification is None
    assert outside_eval.is_ambiguous is True
    assert outside_eval.reason_code == ReasonCode.INSUFFICIENT_DATA

    # Two-sided wicks (attempt up, then attempt down)
    two_sided_wicks = _bars(
        [
            ("103", "107", "101", "104"),
            ("102", "103", "98", "101"),
        ]
    )
    wick_eval = evaluate_breakout(two_sided_wicks, zone)
    assert wick_eval.classification is None
    assert wick_eval.is_ambiguous is True
    assert wick_eval.reason_code == ReasonCode.INSUFFICIENT_DATA

    # Authored direction resolves otherwise ambiguous two-sided attempt
    authored_up = evaluate_breakout(
        two_sided_wicks,
        zone,
        direction=BreakoutDirection.UP,
    )
    assert authored_up.classification == BreakoutClassification.ATTEMPT
    assert authored_up.direction == BreakoutDirection.UP
    assert authored_up.is_ambiguous is False

    # Empty or strictly inside-zone bars -> not ambiguous, insufficient data
    empty_eval = evaluate_breakout([], zone)
    assert empty_eval.classification is None
    assert empty_eval.is_ambiguous is False
    assert empty_eval.reason_code == ReasonCode.INSUFFICIENT_DATA

    inside_eval = evaluate_breakout(_bars([("101", "104", "100.5", "103")]), zone)
    assert inside_eval.classification is None
    assert inside_eval.is_ambiguous is False
    assert inside_eval.reason_code == ReasonCode.INSUFFICIENT_DATA


def test_invalid_inputs_raise_value_error() -> None:
    """Malformed bars, invalid zones, and acceptance_closes < 2 raise ValueError."""
    zone = _zone()
    bad_bar = OHLCBar(
        timestamp="2026-01-05T09:15:00Z",
        open=Decimal("102"),
        high=Decimal("100"),
        low=Decimal("99"),
        close=Decimal("101"),
    )
    with pytest.raises(ValueError, match="OHLC invariant"):
        evaluate_breakout([bad_bar], zone)

    with pytest.raises(ValueError, match="0 <= low < high"):
        evaluate_breakout(_bars([("101", "104", "100", "103")]), _zone("105", "100"))

    with pytest.raises(ValueError, match="acceptance_closes"):
        evaluate_breakout(_bars([("101", "104", "100", "103")]), zone, acceptance_closes=1)
