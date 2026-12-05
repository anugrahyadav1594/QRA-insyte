"""Stage 5: Pure Decimal-safe risk budget, unit risk, and position sizing.

Formulas:
- risk_budget = account_equity * permitted_risk_fraction
- risk_per_unit = |entry_price - stop_price|
- max_position_size = floor(risk_budget / (risk_per_unit + explicit_cost_per_unit))
- Handle zero risk distance without division.
- Position size must be an integer and never exceed the authored safe reference maximum.
"""

from app.domain.level1.contracts import RiskInputs, RiskMetrics


def calculate_risk_metrics(inputs: RiskInputs) -> RiskMetrics:
    """Compute risk budget, risk per unit, and integer maximum safe position size."""
    raise NotImplementedError("Risk calculation is not implemented yet")
