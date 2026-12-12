"""Stage 4: Pure breakout classification from visible candles and authored zones.

Rules:
- Classify attempt, close_beyond_zone, acceptance, retest, and failed_breakout
  strictly from visible candles and authored zone/label inputs.
- Never score or classify on subsequent P/L.
"""

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.domain.level1.candles import validate_ohlc_bar
from app.domain.level1.contracts import BreakoutClassification, OHLCBar, PriceZone, ReasonCode


class BreakoutDirection(StrEnum):
    """Direction of breakout relative to a price zone."""

    UP = "up"
    DOWN = "down"


class BreakoutEvaluation(BaseModel):
    """Structured breakout classification outcome from visible candles only."""

    model_config = ConfigDict(frozen=True)

    classification: BreakoutClassification | None
    direction: BreakoutDirection | None
    is_ambiguous: bool
    reason_code: ReasonCode


def _validate_zone(zone: PriceZone) -> None:
    """Validate authored zone bounds before breakout analysis."""
    if not zone.low.is_finite() or not zone.high.is_finite():
        raise ValueError("Price zone bounds must be finite")
    if zone.low < 0 or zone.high <= zone.low:
        raise ValueError("Price zone must satisfy 0 <= low < high")


def _resolve_direction(
    bars: Sequence[OHLCBar],
    zone: PriceZone,
    authored_direction: BreakoutDirection | None,
) -> tuple[BreakoutDirection | None, bool]:
    """Infer breakout direction if unambiguous, or report (None, is_ambiguous)."""
    if authored_direction is not None:
        return authored_direction, False

    touched_up = False
    touched_down = False

    for bar in bars:
        pierced_up = bar.high > zone.high
        pierced_down = bar.low < zone.low

        if pierced_up and pierced_down:
            return None, True

        if bar.close > zone.high:
            if touched_down:
                return None, True
            return BreakoutDirection.UP, False

        if bar.close < zone.low:
            if touched_up:
                return None, True
            return BreakoutDirection.DOWN, False

        touched_up = touched_up or pierced_up
        touched_down = touched_down or pierced_down
        if touched_up and touched_down:
            return None, True

    if touched_up:
        return BreakoutDirection.UP, False
    if touched_down:
        return BreakoutDirection.DOWN, False
    return None, False


def _classify_directional_breakout(
    bars: Sequence[OHLCBar],
    zone: PriceZone,
    direction: BreakoutDirection,
    acceptance_closes: int,
) -> BreakoutClassification | None:
    """Run deterministic state machine in one resolved breakout direction."""
    state: BreakoutClassification | None = None
    consecutive_closes_beyond = 0
    has_broken_out = False

    for bar in bars:
        if direction == BreakoutDirection.UP:
            closed_beyond = bar.close > zone.high
            pierced_beyond = bar.high > zone.high
            retested_zone = zone.low <= bar.low <= zone.high and bar.close >= zone.high
            failed_close = bar.close < zone.high
        else:
            closed_beyond = bar.close < zone.low
            pierced_beyond = bar.low < zone.low
            retested_zone = zone.low <= bar.high <= zone.high and bar.close <= zone.low
            failed_close = bar.close > zone.low

        if not has_broken_out:
            if closed_beyond:
                has_broken_out = True
                consecutive_closes_beyond = 1
                state = (
                    BreakoutClassification.ACCEPTANCE
                    if consecutive_closes_beyond >= acceptance_closes
                    else BreakoutClassification.CLOSE_BEYOND_ZONE
                )
            elif pierced_beyond:
                state = BreakoutClassification.ATTEMPT
            continue

        if state == BreakoutClassification.FAILED_BREAKOUT:
            continue

        if failed_close:
            state = BreakoutClassification.FAILED_BREAKOUT
            consecutive_closes_beyond = 0
        elif retested_zone:
            state = BreakoutClassification.RETEST
        elif state != BreakoutClassification.RETEST and closed_beyond:
            consecutive_closes_beyond += 1
            if consecutive_closes_beyond >= acceptance_closes:
                state = BreakoutClassification.ACCEPTANCE

    return state


def evaluate_breakout(
    visible_bars: Sequence[OHLCBar],
    zone: PriceZone,
    *,
    direction: BreakoutDirection | None = None,
    acceptance_closes: int = 2,
) -> BreakoutEvaluation:
    """Evaluate breakout classification, direction, and ambiguity from visible candles."""
    _validate_zone(zone)
    if acceptance_closes < 2:
        raise ValueError("acceptance_closes must be at least 2")

    validated_bars = [validate_ohlc_bar(bar) for bar in visible_bars]
    if not validated_bars:
        return BreakoutEvaluation(
            classification=None,
            direction=None,
            is_ambiguous=False,
            reason_code=ReasonCode.INSUFFICIENT_DATA,
        )

    resolved_direction, is_ambiguous = _resolve_direction(validated_bars, zone, direction)
    if is_ambiguous or resolved_direction is None:
        return BreakoutEvaluation(
            classification=None,
            direction=None,
            is_ambiguous=is_ambiguous,
            reason_code=ReasonCode.INSUFFICIENT_DATA,
        )

    classification = _classify_directional_breakout(
        validated_bars,
        zone,
        resolved_direction,
        acceptance_closes,
    )
    if classification is None:
        return BreakoutEvaluation(
            classification=None,
            direction=None,
            is_ambiguous=False,
            reason_code=ReasonCode.INSUFFICIENT_DATA,
        )

    return BreakoutEvaluation(
        classification=classification,
        direction=resolved_direction,
        is_ambiguous=False,
        reason_code=ReasonCode.EXACT_MATCH,
    )


def classify_breakout(
    visible_bars: Sequence[OHLCBar],
    zone: PriceZone,
    *,
    direction: BreakoutDirection | None = None,
    acceptance_closes: int = 2,
) -> BreakoutClassification | None:
    """Classify breakout state using only visible candles and the authored zone."""
    return evaluate_breakout(
        visible_bars,
        zone,
        direction=direction,
        acceptance_closes=acceptance_closes,
    ).classification
