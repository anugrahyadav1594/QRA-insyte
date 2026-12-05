"""Stage 4: Pure breakout classification from visible candles and authored zones.

Rules:
- Classify attempt, close_beyond_zone, acceptance, retest, and failed_breakout
  strictly from visible candles and authored zone/label inputs.
- Never score or classify on subsequent P/L.
"""

from collections.abc import Sequence

from app.domain.level1.contracts import BreakoutClassification, OHLCBar, PriceZone


def classify_breakout(
    visible_bars: Sequence[OHLCBar],
    zone: PriceZone,
) -> BreakoutClassification:
    """Classify breakout state using only visible candles and the authored zone."""
    raise NotImplementedError("Breakout classification is not implemented yet")
