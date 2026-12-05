"""Pure deterministic calculation and evaluation modules for Level 1 Chart Foundations.

All modules in this package are independent of HTTP, database persistence, and UI.
"""

from app.domain.level1.contracts import (
    RUBRIC_TOTAL_MARKS,
    RUBRIC_WEIGHTS,
    BreakoutClassification,
    CandleDirection,
    CandleMetrics,
    ContentValidationError,
    CriticalFlags,
    EvaluationResponse,
    MarketStructureTrend,
    OHLCBar,
    PriceZone,
    QuestionResult,
    ReasonCode,
    RiskInputs,
    RiskMetrics,
    SkillDimension,
    ZoneEvaluation,
)

__all__ = [
    "BreakoutClassification",
    "CandleDirection",
    "CandleMetrics",
    "ContentValidationError",
    "CriticalFlags",
    "EvaluationResponse",
    "MarketStructureTrend",
    "OHLCBar",
    "PriceZone",
    "QuestionResult",
    "RUBRIC_TOTAL_MARKS",
    "RUBRIC_WEIGHTS",
    "ReasonCode",
    "RiskInputs",
    "RiskMetrics",
    "SkillDimension",
    "ZoneEvaluation",
]
