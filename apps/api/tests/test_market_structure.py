"""Unit and boundary tests for Level 1 swing detection and market structure classification."""

from decimal import Decimal

import pytest

from app.domain.level1.contracts import MarketStructureTrend, OHLCBar
from app.domain.level1.market_structure import (
    SwingKind,
    classify_market_structure,
    detect_swing_points,
)


def _bars_from_ranges(ranges: list[tuple[str, str]]) -> list[OHLCBar]:
    """Build valid OHLC bars from (low, high) pairs with midpoint open/close."""
    bars: list[OHLCBar] = []
    for idx, (low_str, high_str) in enumerate(ranges):
        low = Decimal(low_str)
        high = Decimal(high_str)
        mid = (low + high) / Decimal("2")
        bars.append(
            OHLCBar(
                timestamp=f"2026-01-01T09:{15 + idx:02d}:00Z",
                open=mid,
                high=high,
                low=low,
                close=mid,
            )
        )
    return bars


def test_uptrend_hh_and_hl_classification() -> None:
    """Consecutive higher highs and higher lows classify as UPTREND."""
    bars = _bars_from_ranges(
        [
            ("98", "102"),
            ("95", "100"),  # swing low 95
            ("100", "110"),  # swing high 110
            ("99", "106"),  # swing low 99 (HL)
            ("105", "116"),  # swing high 116 (HH)
            ("104", "112"),  # swing low 104 (HL)
            ("110", "122"),  # swing high 122 (HH)
            ("115", "118"),
        ]
    )

    highs, lows = detect_swing_points(bars)
    assert [p.price for p in highs] == [Decimal("110"), Decimal("116"), Decimal("122")]
    assert [p.price for p in lows] == [Decimal("95"), Decimal("99"), Decimal("104")]
    assert all(p.kind == SwingKind.HIGH for p in highs)
    assert all(p.kind == SwingKind.LOW for p in lows)
    assert classify_market_structure(bars) == MarketStructureTrend.UPTREND


def test_downtrend_lh_and_ll_classification() -> None:
    """Consecutive lower highs and lower lows classify as DOWNTREND."""
    bars = _bars_from_ranges(
        [
            ("120", "124"),
            ("122", "128"),  # swing high 128
            ("112", "120"),  # swing low 112
            ("116", "122"),  # swing high 122 (LH)
            ("106", "114"),  # swing low 106 (LL)
            ("110", "116"),  # swing high 116 (LH)
            ("100", "108"),  # swing low 100 (LL)
            ("104", "110"),
        ]
    )

    highs, lows = detect_swing_points(bars)
    assert [p.price for p in highs] == [Decimal("128"), Decimal("122"), Decimal("116")]
    assert [p.price for p in lows] == [Decimal("112"), Decimal("106"), Decimal("100")]
    assert classify_market_structure(bars) == MarketStructureTrend.DOWNTREND


def test_sideways_horizontal_range_and_tolerance() -> None:
    """Equal highs/lows (exact or within tolerance) classify as SIDEWAYS."""
    exact_range = _bars_from_ranges(
        [
            ("102", "108"),
            ("100", "104"),  # swing low 100
            ("104", "110"),  # swing high 110
            ("100", "105"),  # swing low 100
            ("105", "110"),  # swing high 110
            ("102", "106"),
        ]
    )
    assert classify_market_structure(exact_range) == MarketStructureTrend.SIDEWAYS

    noisy_range = _bars_from_ranges(
        [
            ("102", "108"),
            ("100", "104"),  # swing low 100
            ("104", "110"),  # swing high 110
            ("101", "105"),  # swing low 101 (+1)
            ("105", "109"),  # swing high 109 (-1)
            ("102", "106"),
        ]
    )
    # Without tolerance, LH + HL is contracting/ambiguous
    assert classify_market_structure(noisy_range) == MarketStructureTrend.INDETERMINATE
    # Within tolerance 1.5, highs and lows are equal -> SIDEWAYS
    assert (
        classify_market_structure(noisy_range, tolerance=Decimal("1.5"))
        == MarketStructureTrend.SIDEWAYS
    )


def test_flat_plateau_and_constant_bars_swing_detection() -> None:
    """2-bar flat plateau yields one swing; completely flat sequence yields zero swings."""
    plateau = _bars_from_ranges(
        [
            ("95", "100"),
            ("102", "110"),
            ("102", "110"),  # single swing high at second plateau bar
            ("95", "100"),
        ]
    )
    highs, _ = detect_swing_points(plateau)
    assert len(highs) == 1
    assert highs[0].index == 2
    assert highs[0].price == Decimal("110")

    flat = _bars_from_ranges([("100", "100")] * 6)
    flat_highs, flat_lows = detect_swing_points(flat)
    assert flat_highs == []
    assert flat_lows == []
    assert classify_market_structure(flat) == MarketStructureTrend.INDETERMINATE


def test_insufficient_swings_return_indeterminate() -> None:
    """Empty, short, monotonic, or single-swing sequences return INDETERMINATE."""
    assert classify_market_structure([]) == MarketStructureTrend.INDETERMINATE
    assert (
        classify_market_structure(_bars_from_ranges([("100", "105"), ("101", "106")]))
        == MarketStructureTrend.INDETERMINATE
    )

    monotonic = _bars_from_ranges(
        [("100", "102"), ("102", "104"), ("104", "106"), ("106", "108"), ("108", "110")]
    )
    assert classify_market_structure(monotonic) == MarketStructureTrend.INDETERMINATE

    only_one_high_one_low = _bars_from_ranges(
        [
            ("100", "104"),
            ("98", "102"),  # 1 low
            ("102", "108"),  # 1 high
            ("101", "105"),
        ]
    )
    assert classify_market_structure(only_one_high_one_low) == MarketStructureTrend.INDETERMINATE


@pytest.mark.parametrize(
    "ranges",
    [
        # Broadening (HH + LL): highs 110 -> 116, lows 100 -> 96
        [
            ("102", "108"),
            ("100", "104"),
            ("104", "110"),
            ("96", "102"),
            ("105", "116"),
            ("101", "107"),
        ],
        # Contracting (LH + HL): highs 116 -> 110, lows 96 -> 100
        [
            ("102", "108"),
            ("96", "102"),
            ("104", "116"),
            ("100", "105"),
            ("103", "110"),
            ("101", "106"),
        ],
        # Mixed reversal: HH + HL then LH + LL
        [
            ("98", "102"),
            ("95", "100"),  # L 95
            ("100", "110"),  # H 110
            ("99", "106"),  # L 99 (HL)
            ("105", "116"),  # H 116 (HH)
            ("101", "108"),  # L 101 (HL)
            ("104", "112"),  # H 112 (LH)
            ("94", "100"),  # L 94 (LL)
            ("98", "104"),
        ],
        # Asymmetric ascending (EQ_H + HL): highs 110 -> 110, lows 96 -> 100
        [
            ("100", "105"),
            ("96", "102"),
            ("104", "110"),
            ("100", "105"),
            ("104", "110"),
            ("102", "106"),
        ],
    ],
)
def test_ambiguous_or_conflicting_sequences_return_indeterminate(
    ranges: list[tuple[str, str]],
) -> None:
    """Conflicting or mixed swing sequences classify as INDETERMINATE."""
    bars = _bars_from_ranges(ranges)
    assert classify_market_structure(bars) == MarketStructureTrend.INDETERMINATE


def test_invalid_bars_and_parameters_rejected() -> None:
    """Malformed OHLC bars, invalid pivot_window, and bad tolerance raise ValueError."""
    bad_bar = OHLCBar(
        timestamp="2026-01-01T09:15:00Z",
        open=Decimal("100"),
        high=Decimal("95"),
        low=Decimal("98"),
        close=Decimal("99"),
    )
    with pytest.raises(ValueError, match="OHLC invariant"):
        classify_market_structure([bad_bar])

    valid_bars = _bars_from_ranges([("100", "105"), ("101", "106"), ("100", "105")])
    with pytest.raises(ValueError, match="pivot_window"):
        classify_market_structure(valid_bars, pivot_window=0)
    with pytest.raises(ValueError, match="tolerance"):
        classify_market_structure(valid_bars, tolerance=Decimal("-0.1"))
    with pytest.raises(ValueError, match="tolerance"):
        classify_market_structure(valid_bars, tolerance=Decimal("NaN"))
