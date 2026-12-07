"""Unit and boundary tests for Level 1 risk budget, unit risk, and position sizing."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.level1.contracts import RiskInputs
from app.domain.level1.risk import calculate_risk_metrics, validate_risk_inputs


def _risk_inputs(
    *,
    account_equity: str = "100000.00",
    permitted_risk_fraction: str = "0.01",
    entry_price: str = "250.00",
    stop_price: str = "240.00",
    lot_size: int = 1,
    cost_per_unit: str = "0",
) -> RiskInputs:
    return RiskInputs(
        account_equity=Decimal(account_equity),
        permitted_risk_fraction=Decimal(permitted_risk_fraction),
        entry_price=Decimal(entry_price),
        stop_price=Decimal(stop_price),
        lot_size=lot_size,
        cost_per_unit=Decimal(cost_per_unit),
    )


def test_normal_long_and_short_risk_calculations() -> None:
    """Normal long and short setups compute exact risk budget, unit risk, and integer size."""
    long_metrics = calculate_risk_metrics(_risk_inputs())
    assert long_metrics.risk_budget == Decimal("1000.00")
    assert long_metrics.risk_per_unit == Decimal("10.00")
    assert long_metrics.max_position_size == 100

    short_metrics = calculate_risk_metrics(
        _risk_inputs(
            account_equity="50000.00",
            permitted_risk_fraction="0.02",
            entry_price="240.00",
            stop_price="250.00",
        )
    )
    assert short_metrics.risk_budget == Decimal("1000.00")
    assert short_metrics.risk_per_unit == Decimal("10.00")
    assert short_metrics.max_position_size == 100


def test_decimal_precision_avoids_float_drift() -> None:
    """Decimal floor division handles exact 0.30 / 0.10 boundary without float drift."""
    metrics = calculate_risk_metrics(
        _risk_inputs(
            account_equity="30.00",
            permitted_risk_fraction="0.01",
            entry_price="10.10",
            stop_price="10.00",
        )
    )
    assert metrics.risk_budget == Decimal("0.30")
    assert metrics.risk_per_unit == Decimal("0.10")
    assert metrics.max_position_size == 3


def test_floor_rounding_never_exceeds_risk_budget() -> None:
    """Fractional quantities always floor down, including when constrained by lot_size."""
    metrics = calculate_risk_metrics(
        _risk_inputs(
            account_equity="100000.00",
            permitted_risk_fraction="0.01",
            entry_price="133.34",
            stop_price="100.00",
        )
    )
    # 1000 / 33.34 = 29.994... -> must floor to 29, never 30
    assert metrics.max_position_size == 29

    lot_metrics = calculate_risk_metrics(
        _risk_inputs(
            account_equity="100000.00",
            permitted_risk_fraction="0.01",
            entry_price="116.00",
            stop_price="100.00",
            lot_size=25,
        )
    )
    # 1000 / 16 = 62 -> floored to multiple of lot_size 25 -> 50
    assert lot_metrics.max_position_size == 50


def test_cost_buffer_reduces_safe_position_size() -> None:
    """Explicit per-unit cost buffer increases effective unit risk and adjusts quantity."""
    metrics = calculate_risk_metrics(
        _risk_inputs(
            account_equity="100000.00",
            permitted_risk_fraction="0.01",
            entry_price="109.50",
            stop_price="100.00",
            cost_per_unit="1.00",
        )
    )
    assert metrics.risk_budget == Decimal("1000.00")
    assert metrics.risk_per_unit == Decimal("9.50")
    # 1000 / (9.50 + 1.00) = 95.238... -> 95
    assert metrics.max_position_size == 95


def test_zero_risk_distance_rejected_without_division() -> None:
    """Equal entry and stop prices raise ValueError rather than ZeroDivisionError."""
    inputs = _risk_inputs(entry_price="250.00", stop_price="250.00")

    with pytest.raises(ValueError, match="Zero risk distance"):
        validate_risk_inputs(inputs)
    with pytest.raises(ValueError, match="Zero risk distance"):
        calculate_risk_metrics(inputs)


def test_insufficient_capital_returns_zero_position_size() -> None:
    """When risk budget cannot cover one unit or one full lot, max_position_size is 0."""
    unit_shortfall = calculate_risk_metrics(
        _risk_inputs(
            account_equity="500.00",
            permitted_risk_fraction="0.01",
            entry_price="110.00",
            stop_price="100.00",
        )
    )
    assert unit_shortfall.risk_budget == Decimal("5.00")
    assert unit_shortfall.risk_per_unit == Decimal("10.00")
    assert unit_shortfall.max_position_size == 0

    lot_shortfall = calculate_risk_metrics(
        _risk_inputs(
            account_equity="20000.00",
            permitted_risk_fraction="0.01",
            entry_price="110.00",
            stop_price="100.00",
            lot_size=25,
        )
    )
    assert lot_shortfall.risk_budget == Decimal("200.00")
    assert lot_shortfall.max_position_size == 0


@pytest.mark.parametrize(
    ("field_name", "bad_value", "expected_error"),
    [
        ("account_equity", Decimal("0"), "account_equity"),
        ("account_equity", Decimal("-1000"), "account_equity"),
        ("permitted_risk_fraction", Decimal("0"), "permitted_risk_fraction"),
        ("permitted_risk_fraction", Decimal("-0.01"), "permitted_risk_fraction"),
        ("permitted_risk_fraction", Decimal("1.01"), "permitted_risk_fraction"),
        ("entry_price", Decimal("0"), "entry_price"),
        ("entry_price", Decimal("-10"), "entry_price"),
        ("stop_price", Decimal("0"), "stop_price"),
        ("stop_price", Decimal("-5"), "stop_price"),
        ("cost_per_unit", Decimal("-0.01"), "cost_per_unit"),
    ],
)
def test_invalid_numeric_bounds_rejected(
    field_name: str,
    bad_value: Decimal,
    expected_error: str,
) -> None:
    """Out-of-range domain inputs raise ValueError."""
    inputs = _risk_inputs().model_copy(update={field_name: bad_value})

    with pytest.raises(ValueError, match=expected_error):
        validate_risk_inputs(inputs)
    with pytest.raises(ValueError, match=expected_error):
        calculate_risk_metrics(inputs)


@pytest.mark.parametrize(
    "field_name",
    [
        "account_equity",
        "permitted_risk_fraction",
        "entry_price",
        "stop_price",
        "cost_per_unit",
    ],
)
@pytest.mark.parametrize(
    "bad_value",
    [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")],
)
def test_non_finite_risk_inputs_rejected(field_name: str, bad_value: Decimal) -> None:
    """NaN and +/-Infinity in any Decimal risk field are rejected."""
    corrupted = _risk_inputs().model_copy(update={field_name: bad_value})

    with pytest.raises(ValueError, match="must be finite"):
        validate_risk_inputs(corrupted)
    with pytest.raises(ValueError, match="must be finite"):
        calculate_risk_metrics(corrupted)


def test_invalid_lot_size_rejected() -> None:
    """lot_size < 1 fails both Pydantic schema validation and direct validator guard."""
    with pytest.raises(ValidationError):
        _risk_inputs(lot_size=0)

    unvalidated = RiskInputs.model_construct(
        account_equity=Decimal("100000"),
        permitted_risk_fraction=Decimal("0.01"),
        entry_price=Decimal("110"),
        stop_price=Decimal("100"),
        lot_size=0,
        cost_per_unit=Decimal("0"),
    )
    with pytest.raises(ValueError, match="lot_size"):
        validate_risk_inputs(unvalidated)
