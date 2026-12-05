"""Three-case practical assessment evaluation and deterministic tolerance scoring.

Rules:
- Aggregate three cases totaling 100 marks using reviewed blueprint allocations.
- Raise ContentValidationError if case-level marks are missing or do not sum to 100.
- Price tolerance default: max(minimum_tick, 0.25 * ATR(14)) with frozen scenario ATR params.
- Return critical flags separately (risk_budget_correct, risk_per_unit_correct,
  max_position_size_correct).
- Keep awarded marks, correctness, and reason codes decoupled from explanatory feedback text.
"""

from decimal import Decimal
from typing import Any

from app.domain.level1.contracts import EvaluationResponse


def compute_price_tolerance(minimum_tick: Decimal, atr_14: Decimal) -> Decimal:
    """Return max(minimum_tick, 0.25 * atr_14) using Decimal-safe arithmetic."""
    raise NotImplementedError("Price tolerance calculation is not implemented yet")


def evaluate_assessment(
    *,
    blueprint: dict[str, Any],
    submissions: dict[str, Any],
    rubric_version: str,
) -> EvaluationResponse:
    """Deterministically evaluate a three-case Level 1 assessment attempt."""
    raise NotImplementedError("Assessment evaluation is not implemented yet")
