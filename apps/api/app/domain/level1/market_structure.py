"""Stage 2: Pure market structure representation and classification.

Rules:
- Represent swing highs and swing lows from visible OHLC bars.
- HH + HL supports uptrend; LH + LL supports downtrend.
- Overlapping, unclear, or insufficient swings classify as sideways or indeterminate.
"""

from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.domain.level1.candles import validate_ohlc_bar
from app.domain.level1.contracts import MarketStructureTrend, OHLCBar


class SwingKind(StrEnum):
    """Type of detected local price pivot."""

    HIGH = "high"
    LOW = "low"


class SwingPoint(BaseModel):
    """Detected swing high or swing low on a visible bar sequence."""

    model_config = ConfigDict(frozen=True)

    index: int
    timestamp: str
    price: Decimal
    kind: SwingKind


class _PairRelation(StrEnum):
    HIGHER = "higher"
    LOWER = "lower"
    EQUAL = "equal"


def detect_swing_points(
    bars: Sequence[OHLCBar],
    *,
    pivot_window: int = 1,
) -> tuple[list[SwingPoint], list[SwingPoint]]:
    """Validate OHLC bars and return detected (swing_highs, swing_lows)."""
    if pivot_window < 1:
        raise ValueError("pivot_window must be at least 1")

    validated = [validate_ohlc_bar(bar) for bar in bars]
    if len(validated) < (2 * pivot_window + 1):
        return [], []

    swing_highs: list[SwingPoint] = []
    swing_lows: list[SwingPoint] = []

    for idx in range(pivot_window, len(validated) - pivot_window):
        bar = validated[idx]
        left = validated[idx - pivot_window : idx]
        right = validated[idx + 1 : idx + 1 + pivot_window]

        if all(bar.high >= nb.high for nb in left) and all(bar.high > nb.high for nb in right):
            swing_highs.append(
                SwingPoint(
                    index=idx,
                    timestamp=bar.timestamp,
                    price=bar.high,
                    kind=SwingKind.HIGH,
                )
            )

        if all(bar.low <= nb.low for nb in left) and all(bar.low < nb.low for nb in right):
            swing_lows.append(
                SwingPoint(
                    index=idx,
                    timestamp=bar.timestamp,
                    price=bar.low,
                    kind=SwingKind.LOW,
                )
            )

    return swing_highs, swing_lows


def _compare_swings(points: Sequence[SwingPoint], tolerance: Decimal) -> set[_PairRelation]:
    """Return the set of directional relations across consecutive swing points."""
    relations: set[_PairRelation] = set()
    for prev, curr in zip(points, points[1:], strict=False):
        diff = curr.price - prev.price
        if diff > tolerance:
            relations.add(_PairRelation.HIGHER)
        elif -diff > tolerance:
            relations.add(_PairRelation.LOWER)
        else:
            relations.add(_PairRelation.EQUAL)
    return relations


def classify_market_structure(
    bars: Sequence[OHLCBar],
    *,
    pivot_window: int = 1,
    tolerance: Decimal = Decimal("0"),
) -> MarketStructureTrend:
    """Classify visible market structure from an ordered sequence of OHLC bars."""
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")

    swing_highs, swing_lows = detect_swing_points(bars, pivot_window=pivot_window)
    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return MarketStructureTrend.INDETERMINATE

    high_relations = _compare_swings(swing_highs, tolerance)
    low_relations = _compare_swings(swing_lows, tolerance)

    if high_relations == {_PairRelation.HIGHER} and low_relations == {_PairRelation.HIGHER}:
        return MarketStructureTrend.UPTREND

    if high_relations == {_PairRelation.LOWER} and low_relations == {_PairRelation.LOWER}:
        return MarketStructureTrend.DOWNTREND

    if (
        high_relations == {_PairRelation.EQUAL}
        and low_relations == {_PairRelation.EQUAL}
        and min(p.price for p in swing_highs) > max(p.price for p in swing_lows)
    ):
        return MarketStructureTrend.SIDEWAYS

    return MarketStructureTrend.INDETERMINATE
