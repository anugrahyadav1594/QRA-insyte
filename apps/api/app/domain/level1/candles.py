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

from app.domain.level1.contracts import CandleDirection, CandleMetrics, OHLCBar


def validate_ohlc_bar(bar: OHLCBar) -> OHLCBar:
    """Validate OHLC invariants for a single bar and raise ValueError on violation."""
    if not bar.timestamp.strip():
        raise ValueError("OHLC bar timestamp must not be empty")

    for field_name, value in (
        ("open", bar.open),
        ("high", bar.high),
        ("low", bar.low),
        ("close", bar.close),
    ):
        if not value.is_finite():
            raise ValueError(f"OHLC field '{field_name}' must be finite")

    if bar.volume is not None:
        if not bar.volume.is_finite():
            raise ValueError("OHLC field 'volume' must be finite")
        if bar.volume < 0:
            raise ValueError("OHLC field 'volume' must be non-negative")

    if bar.high < bar.low:
        raise ValueError("OHLC invariant violated: high < low")
    if bar.high < max(bar.open, bar.close):
        raise ValueError("OHLC invariant violated: high < max(open, close)")
    if bar.low > min(bar.open, bar.close):
        raise ValueError("OHLC invariant violated: low > min(open, close)")

    return bar


def compute_candle_metrics(bar: OHLCBar) -> CandleMetrics:
    """Validate an OHLC bar and return its body, range, wicks, and direction."""
    validated = validate_ohlc_bar(bar)

    body_top = max(validated.open, validated.close)
    body_bottom = min(validated.open, validated.close)

    if validated.close > validated.open:
        direction = CandleDirection.BULLISH
    elif validated.close < validated.open:
        direction = CandleDirection.BEARISH
    else:
        direction = CandleDirection.NEUTRAL

    return CandleMetrics(
        body=abs(validated.close - validated.open),
        range=validated.high - validated.low,
        upper_wick=validated.high - body_top,
        lower_wick=body_bottom - validated.low,
        direction=direction,
    )
