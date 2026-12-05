"""Stage 2: Pure market structure representation and classification.

Rules:
- Represent swing highs and swing lows from visible OHLC bars.
- HH + HL supports uptrend; LH + LL supports downtrend.
- Overlapping, unclear, or insufficient swings classify as sideways or indeterminate.
"""

from collections.abc import Sequence

from app.domain.level1.contracts import MarketStructureTrend, OHLCBar


def classify_market_structure(bars: Sequence[OHLCBar]) -> MarketStructureTrend:
    """Classify visible market structure from an ordered sequence of OHLC bars."""
    raise NotImplementedError("Market structure classification is not implemented yet")
