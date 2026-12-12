"""Exact instrument and unit rules at the boundary of the Level 1 evaluator."""

import re
from decimal import Decimal, InvalidOperation
from math import gcd
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError, field_validator

from app.schemas.assessment import ZoneAnswer

PLAIN_DECIMAL = re.compile(r"[0-9]{1,30}(?:\.[0-9]{1,30})?")
MAX_QUANTITY = 10**18


class NumericInputError(ValueError):
    pass


class ContentError(ValueError):
    """An immutable authoring error that retrying an evaluation cannot resolve."""


class Precision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tick_size: Decimal | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    currency_decimals: Annotated[StrictInt, Field(ge=0, le=30)] | None = None
    risk_per_unit_increment: Decimal | None = None

    @field_validator("tick_size", "risk_per_unit_increment", mode="before")
    @classmethod
    def positive_increment(cls, value):
        if value is None:
            return None
        return learner_decimal(str(value) if type(value) is int else value)

    def increment(self, unit: str) -> Decimal:
        if unit == "price" and self.tick_size is not None:
            return self.tick_size
        if unit == "currency" and self.currency is not None and self.currency_decimals is not None:
            return Decimal((0, (1,), -self.currency_decimals))
        if unit == "risk_per_unit" and self.risk_per_unit_increment is not None:
            return self.risk_per_unit_increment
        raise ContentError("Required assessment unit precision is missing")


def precision_for(config: dict) -> Precision:
    try:
        return Precision.model_validate(config.get("assessment_precision", {}))
    except (ValidationError, NumericInputError):
        raise ContentError("Invalid assessment precision configuration") from None


def learner_decimal(value: object, *, allow_zero: bool = False) -> Decimal:
    if not isinstance(value, str) or not PLAIN_DECIMAL.fullmatch(value):
        raise NumericInputError("Expected a bounded plain decimal string")
    number = Decimal(value)
    if not allow_zero and number.is_zero():
        raise NumericInputError("Expected a positive decimal")
    return number


def exact_multiple(value: Decimal, increment: Decimal) -> bool:
    # Decimal remainder can round or raise for a quotient wider than the ambient context.
    numerator, denominator = value.as_integer_ratio()
    step_numerator, step_denominator = increment.as_integer_ratio()
    return (numerator * step_denominator) % (denominator * step_numerator) == 0


def learner_amount(value: object, increment: Decimal, *, allow_zero: bool = False) -> Decimal:
    number = learner_decimal(value, allow_zero=allow_zero)
    if not exact_multiple(number, increment):
        raise NumericInputError("Value does not match the configured increment")
    return number


def percentage_to_fraction(value: object) -> Decimal:
    percentage = learner_amount(value, Decimal("0.0001"))
    if percentage > 100:
        raise NumericInputError("Risk percentage exceeds 100")
    sign, digits, exponent = percentage.as_tuple()
    return Decimal((sign, digits, exponent - 2))


def grading_decimal(value: object) -> Decimal:
    """Parse an authored parameter without applying any learner tick or currency rule."""
    if type(value) not in (int, str, Decimal) or len(str(value)) > 96:
        raise NumericInputError("Invalid authored decimal")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise NumericInputError("Invalid authored decimal") from None
    if not number.is_finite() or abs(number.adjusted()) > 64 or abs(number.as_tuple().exponent) > 64:
        raise NumericInputError("Invalid authored decimal")
    return number


def authored_amount(value: object, increment: Decimal, *, allow_zero: bool = False) -> Decimal:
    number = grading_decimal(value)
    if number < 0 or (not allow_zero and number.is_zero()) or not exact_multiple(number, increment):
        raise NumericInputError("Authored value does not match its unit")
    return number


def quantity(value: object, lot: int) -> int:
    if type(value) is int:
        units = value
    else:
        number = learner_amount(value, Decimal(1), allow_zero=True)
        if number > MAX_QUANTITY:
            raise NumericInputError("Quantity exceeds the supported range")
        units = int(number)
    if not 0 <= units <= MAX_QUANTITY or units % lot:
        raise NumericInputError("Quantity does not match its configured lot size")
    return units


def risk_inputs(question: dict, case: dict) -> dict:
    data = question.get("risk_inputs", case.get("risk_inputs"))
    if not isinstance(data, dict) or not data:
        raise ContentError("Missing authored risk inputs")
    return data


def lot_size(question: dict, case: dict) -> int:
    lot = risk_inputs(question, case).get("lot_size")
    if type(lot) is not int or not 1 <= lot <= MAX_QUANTITY:
        raise ContentError("Invalid authored lot size")
    return lot


def normalize_percentage(inputs: dict) -> dict:
    if "permitted_risk_percent" not in inputs:
        return inputs
    if "permitted_risk_fraction" in inputs:
        raise ContentError("Supply exactly one authored risk percentage representation")
    values = dict(inputs)
    percent = values.pop("permitted_risk_percent")
    try:
        values["permitted_risk_fraction"] = percentage_to_fraction(percent)
    except NumericInputError:
        raise ContentError("Invalid authored risk percentage") from None
    return values


def nearest_grid_value(value: Decimal, increment: Decimal) -> Decimal:
    """Find the exact nearest positive grid point for a private preflight probe."""
    value_n, value_d = value.as_integer_ratio()
    step_n, step_d = increment.as_integer_ratio()
    whole, remainder = divmod(value_n * step_d, value_d * step_n)
    ticks = max(1, whole + (2 * remainder >= value_d * step_n))
    _, digits, exponent = increment.as_tuple()
    coefficient = ticks * int("".join(map(str, digits)))
    return Decimal((0, tuple(map(int, str(coefficient))), exponent))


def validate_numeric_answer(format_: str, metric: str | None, answer, units: Precision, lot: int = 1) -> None:
    if format_ == "price_zone":
        if not isinstance(answer, ZoneAnswer):
            raise NumericInputError("Expected a price interval")
        grid = units.increment("price")
        if learner_amount(answer.low, grid) >= learner_amount(answer.high, grid):
            raise NumericInputError("Expected increasing price bounds")
    elif format_ == "price_level":
        learner_amount(answer, units.increment("price"))
    elif format_ == "risk_value":
        learner_amount(answer, units.increment("currency" if metric == "risk_budget" else "risk_per_unit"))
    elif format_ == "position_size":
        quantity(answer, lot)
