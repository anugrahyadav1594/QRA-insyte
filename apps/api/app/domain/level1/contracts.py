"""Typed contracts, rubric constants, and reason codes for Level 1 evaluation."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ContentValidationError(ValueError):
    """Raised when a scenario or case blueprint violates authoring invariants."""


class SkillDimension(StrEnum):
    """The six skill rubric dimensions for the Level 1 three-case assessment."""

    MARKET_STRUCTURE = "market_structure"
    PRICE_ZONE_PLACEMENT = "price_zone_placement"
    SETUP_CLASSIFICATION = "setup_classification"
    INVALIDATION_STOP_LOGIC = "invalidation_stop_logic"
    POSITION_SIZING_RISK = "position_sizing_risk"
    DECISION_RATIONALE = "decision_rationale"


RUBRIC_WEIGHTS: dict[SkillDimension, Decimal] = {
    SkillDimension.MARKET_STRUCTURE: Decimal("20"),
    SkillDimension.PRICE_ZONE_PLACEMENT: Decimal("15"),
    SkillDimension.SETUP_CLASSIFICATION: Decimal("20"),
    SkillDimension.INVALIDATION_STOP_LOGIC: Decimal("20"),
    SkillDimension.POSITION_SIZING_RISK: Decimal("20"),
    SkillDimension.DECISION_RATIONALE: Decimal("5"),
}

RUBRIC_TOTAL_MARKS = Decimal("100")


class ReasonCode(StrEnum):
    """Deterministic grading reason codes decoupled from UI feedback copy."""

    EXACT_MATCH = "EXACT_MATCH"
    WITHIN_TOLERANCE = "WITHIN_TOLERANCE"
    OUTSIDE_TOLERANCE = "OUTSIDE_TOLERANCE"
    INVALID_INPUT = "INVALID_INPUT"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class CandleDirection(StrEnum):
    """Close-relative-to-open classification for a single OHLC candle."""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class MarketStructureTrend(StrEnum):
    """Visible market structure classification without predictive certainty."""

    UPTREND = "uptrend"
    DOWNTREND = "downtrend"
    SIDEWAYS = "sideways"
    INDETERMINATE = "indeterminate"


class BreakoutClassification(StrEnum):
    """Authored/visible breakout state relative to a key price zone."""

    ATTEMPT = "attempt"
    CLOSE_BEYOND_ZONE = "close_beyond_zone"
    ACCEPTANCE = "acceptance"
    RETEST = "retest"
    FAILED_BREAKOUT = "failed_breakout"


class OHLCBar(BaseModel):
    """Decimal-safe OHLCV candle record."""

    model_config = ConfigDict(frozen=True)

    timestamp: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None


class CandleMetrics(BaseModel):
    """Derived single-candle measurements."""

    model_config = ConfigDict(frozen=True)

    body: Decimal
    range: Decimal
    upper_wick: Decimal
    lower_wick: Decimal
    direction: CandleDirection


class PriceZone(BaseModel):
    """Half-open or closed price interval representing a support/resistance zone."""

    model_config = ConfigDict(frozen=True)

    low: Decimal
    high: Decimal


class ZoneEvaluation(BaseModel):
    """Deterministic comparison between learner zone and reference zone."""

    model_config = ConfigDict(frozen=True)

    iou: Decimal
    awarded_fraction: Decimal
    reason_code: ReasonCode


class RiskInputs(BaseModel):
    """Explicit scenario-supplied inputs for position sizing and risk calculations."""

    model_config = ConfigDict(frozen=True)

    account_equity: Decimal
    permitted_risk_fraction: Decimal
    entry_price: Decimal
    stop_price: Decimal
    lot_size: int = Field(default=1, ge=1)
    cost_per_unit: Decimal = Decimal("0")


class RiskMetrics(BaseModel):
    """Calculated risk budget, unit risk, and integer maximum safe quantity."""

    model_config = ConfigDict(frozen=True)

    risk_budget: Decimal
    risk_per_unit: Decimal
    max_position_size: int


class CriticalFlags(BaseModel):
    """Three independent critical graduation checks."""

    model_config = ConfigDict(frozen=True)

    risk_budget_correct: bool
    risk_per_unit_correct: bool
    max_position_size_correct: bool


class QuestionResult(BaseModel):
    """Deterministic grading outcome for a single authored assessment question."""

    model_config = ConfigDict(frozen=True)

    question_id: str
    skill_dimension: SkillDimension
    awarded_marks: Decimal
    max_marks: Decimal
    is_correct: bool
    reason_code: ReasonCode


class EvaluationResponse(BaseModel):
    """Versioned structured evaluation output returned to the backend API."""

    model_config = ConfigDict(frozen=True)

    score: Decimal
    skill_scores: dict[SkillDimension, Decimal]
    question_results: list[QuestionResult]
    critical_flags: CriticalFlags
    skill_feedback: dict[SkillDimension, str]
    rubric_version: str
