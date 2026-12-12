"""Stage 5: Pure Decimal-safe risk budget, unit risk, and position sizing.

Formulas:
- risk_budget = account_equity * permitted_risk_fraction
- risk_per_unit = |entry_price - stop_price|
- max_position_size = floor(risk_budget / (risk_per_unit + explicit_cost_per_unit))
- Handle zero risk distance without division.
- Position size must be an integer and never exceed the authored safe reference maximum.
"""

from app.domain.level1.contracts import RiskInputs, RiskMetrics


def validate_risk_inputs(inputs: RiskInputs) -> RiskInputs:
    """Validate risk calculation inputs and raise ValueError on invalid or zero-distance data."""
    for field_name, value in (
        ("account_equity", inputs.account_equity),
        ("permitted_risk_fraction", inputs.permitted_risk_fraction),
        ("entry_price", inputs.entry_price),
        ("stop_price", inputs.stop_price),
        ("cost_per_unit", inputs.cost_per_unit),
    ):
        if not value.is_finite():
            raise ValueError(f"Risk input '{field_name}' must be finite")

    if inputs.account_equity <= 0:
        raise ValueError("Risk input 'account_equity' must be positive")
    if inputs.permitted_risk_fraction <= 0 or inputs.permitted_risk_fraction > 1:
        raise ValueError("Risk input 'permitted_risk_fraction' must be in (0, 1]")
    if inputs.entry_price <= 0:
        raise ValueError("Risk input 'entry_price' must be positive")
    if inputs.stop_price <= 0:
        raise ValueError("Risk input 'stop_price' must be positive")
    if inputs.cost_per_unit < 0:
        raise ValueError("Risk input 'cost_per_unit' must be non-negative")
    if inputs.lot_size < 1:
        raise ValueError("Risk input 'lot_size' must be at least 1")

    if inputs.entry_price == inputs.stop_price:
        raise ValueError("Zero risk distance: entry_price and stop_price must differ")

    return inputs


def calculate_risk_metrics(inputs: RiskInputs) -> RiskMetrics:
    """Compute risk budget, risk per unit, and integer maximum safe position size."""
    validated = validate_risk_inputs(inputs)

    risk_budget = validated.account_equity * validated.permitted_risk_fraction
    risk_per_unit = abs(validated.entry_price - validated.stop_price)
    effective_unit_risk = risk_per_unit + validated.cost_per_unit

    raw_units = int(risk_budget // effective_unit_risk)
    max_position_size = (raw_units // validated.lot_size) * validated.lot_size

    return RiskMetrics(
        risk_budget=risk_budget,
        risk_per_unit=risk_per_unit,
        max_position_size=max_position_size,
    )
