"""Stage 1: Pure OHLC validation and single-candle calculations.

Invariants:
- Reject records where high < max(open, close), low > min(open, close), high < low,
  values are non-finite, or required fields are missing.
- body = |C - O|
- range = H - L
- upper_wick = H - max(O, C)
- lower_wick = min(O, C) - L
- direction: bullish if C > O, bearish if C < O, neutral if C == O.
"""

from app.domain.level1.contracts import CandleMetrics, OHLCBar


def validate_ohlc_bar(bar: OHLCBar) -> OHLCBar:
    """Validate OHLC invariants for a single bar and raise ValueError on violation."""
    raise NotImplementedError("OHLC invariant validation is not implemented yet")


def compute_candle_metrics(bar: OHLCBar) -> CandleMetrics:
    """Validate an OHLC bar and return its body, range, wicks, and direction."""
    raise NotImplementedError("Single-candle calculation is not implemented yet")
