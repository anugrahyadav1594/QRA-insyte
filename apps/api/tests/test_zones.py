"""Unit and boundary tests for Level 1 price-zone overlap and validation."""

from decimal import Decimal

import pytest

from app.domain.level1.contracts import PriceZone, ReasonCode
from app.domain.level1.zones import evaluate_price_zone


def _zone(low: str, high: str) -> PriceZone:
    return PriceZone(low=Decimal(low), high=Decimal(high))


def test_exact_zone_match() -> None:
    """Identical learner and reference zones return IoU 1, full credit, and EXACT_MATCH."""
    ref = _zone("100.00", "110.00")
    result = evaluate_price_zone(ref, ref, max_width=Decimal("15.00"))

    assert result.iou == Decimal("1")
    assert result.awarded_fraction == Decimal("1")
    assert result.reason_code == ReasonCode.EXACT_MATCH


def test_iou_threshold_boundaries() -> None:
    """Verify exact IoU boundaries at 0.50, 0.49, 0.25, and 0.24."""
    # IoU = 10 / 20 = 0.50 -> full credit
    at_full = evaluate_price_zone(
        _zone("100", "120"),
        _zone("100", "110"),
        max_width=Decimal("25"),
    )
    assert at_full.iou == Decimal("0.5")
    assert at_full.awarded_fraction == Decimal("1")
    assert at_full.reason_code == ReasonCode.WITHIN_TOLERANCE

    # IoU = 49 / 100 = 0.49 -> partial credit
    below_full = evaluate_price_zone(
        _zone("100", "200"),
        _zone("100", "149"),
        max_width=Decimal("120"),
    )
    assert below_full.iou == Decimal("0.49")
    assert below_full.awarded_fraction == Decimal("0.50")
    assert below_full.reason_code == ReasonCode.WITHIN_TOLERANCE

    # IoU = 10 / 40 = 0.25 -> partial credit
    at_partial = evaluate_price_zone(
        _zone("100", "140"),
        _zone("100", "110"),
        max_width=Decimal("50"),
    )
    assert at_partial.iou == Decimal("0.25")
    assert at_partial.awarded_fraction == Decimal("0.50")
    assert at_partial.reason_code == ReasonCode.WITHIN_TOLERANCE

    # IoU = 24 / 100 = 0.24 -> zero credit
    below_partial = evaluate_price_zone(
        _zone("100", "200"),
        _zone("100", "124"),
        max_width=Decimal("120"),
    )
    assert below_partial.iou == Decimal("0.24")
    assert below_partial.awarded_fraction == Decimal("0")
    assert below_partial.reason_code == ReasonCode.OUTSIDE_TOLERANCE


def test_shifted_partial_overlap_and_custom_thresholds() -> None:
    """Shifted zone computes exact intersection/union and respects frozen config overrides."""
    # [105, 115] vs [100, 110] -> intersection 5, union 15 -> IoU = 1/3
    result = evaluate_price_zone(
        _zone("105", "115"),
        _zone("100", "110"),
        max_width=Decimal("15"),
    )
    assert result.iou == Decimal("5") / Decimal("15")
    assert result.awarded_fraction == Decimal("0.50")
    assert result.reason_code == ReasonCode.WITHIN_TOLERANCE

    custom = evaluate_price_zone(
        _zone("105", "115"),
        _zone("100", "110"),
        max_width=Decimal("15"),
        full_credit_iou=Decimal("0.60"),
        partial_credit_iou=Decimal("0.30"),
        partial_credit_fraction=Decimal("0.40"),
    )
    assert custom.awarded_fraction == Decimal("0.40")
    assert custom.reason_code == ReasonCode.WITHIN_TOLERANCE


def test_disjoint_and_boundary_touching_zones() -> None:
    """Disjoint or single-point touching zones have IoU 0 and zero credit."""
    disjoint = evaluate_price_zone(
        _zone("120", "130"),
        _zone("100", "110"),
        max_width=Decimal("20"),
    )
    assert disjoint.iou == Decimal("0")
    assert disjoint.awarded_fraction == Decimal("0")
    assert disjoint.reason_code == ReasonCode.OUTSIDE_TOLERANCE

    touching = evaluate_price_zone(
        _zone("110", "120"),
        _zone("100", "110"),
        max_width=Decimal("20"),
    )
    assert touching.iou == Decimal("0")
    assert touching.awarded_fraction == Decimal("0")
    assert touching.reason_code == ReasonCode.OUTSIDE_TOLERANCE


def test_too_wide_zone_receives_zero_even_with_high_iou() -> None:
    """Learner zone exceeding max_width gets zero credit while exact max_width is allowed."""
    # [95, 115] has width 20 and IoU 0.50 against [100, 110]
    too_wide = evaluate_price_zone(
        _zone("95", "115"),
        _zone("100", "110"),
        max_width=Decimal("15"),
    )
    assert too_wide.iou == Decimal("0.5")
    assert too_wide.awarded_fraction == Decimal("0")
    assert too_wide.reason_code == ReasonCode.OUTSIDE_TOLERANCE

    at_max_width = evaluate_price_zone(
        _zone("95", "115"),
        _zone("100", "110"),
        max_width=Decimal("20"),
    )
    assert at_max_width.iou == Decimal("0.5")
    assert at_max_width.awarded_fraction == Decimal("1")
    assert at_max_width.reason_code == ReasonCode.WITHIN_TOLERANCE


def test_reaction_cluster_distance_enforcement() -> None:
    """Zones farther from the reaction-cluster anchor than max_cluster_distance score zero."""
    within_anchor = evaluate_price_zone(
        _zone("102", "112"),
        _zone("100", "110"),
        max_width=Decimal("15"),
        reaction_cluster_anchor=Decimal("105"),
        max_cluster_distance=Decimal("2"),
    )
    assert within_anchor.awarded_fraction == Decimal("1")
    assert within_anchor.reason_code == ReasonCode.WITHIN_TOLERANCE

    outside_anchor = evaluate_price_zone(
        _zone("106", "116"),
        _zone("100", "110"),
        max_width=Decimal("15"),
        reaction_cluster_anchor=Decimal("102"),
        max_cluster_distance=Decimal("3"),
    )
    assert outside_anchor.awarded_fraction == Decimal("0")
    assert outside_anchor.reason_code == ReasonCode.OUTSIDE_TOLERANCE

    outside_gap = evaluate_price_zone(
        _zone("115", "125"),
        _zone("100", "110"),
        max_width=Decimal("15"),
        max_cluster_distance=Decimal("4"),
    )
    assert outside_gap.awarded_fraction == Decimal("0")
    assert outside_gap.reason_code == ReasonCode.OUTSIDE_TOLERANCE


@pytest.mark.parametrize(
    "bad_learner",
    [
        PriceZone(low=Decimal("105"), high=Decimal("105")),  # zero width
        PriceZone(low=Decimal("110"), high=Decimal("100")),  # inverted
        PriceZone(low=Decimal("-5"), high=Decimal("10")),  # negative bound
        PriceZone.model_construct(low=Decimal("NaN"), high=Decimal("110")),
        PriceZone.model_construct(low=Decimal("100"), high=Decimal("Infinity")),
        PriceZone.model_construct(low=Decimal("-Infinity"), high=Decimal("110")),
    ],
)
def test_invalid_learner_zone_returns_invalid_input(bad_learner: PriceZone) -> None:
    """Invalid learner zone geometry or non-finite values return INVALID_INPUT with zero credit."""
    result = evaluate_price_zone(
        bad_learner,
        _zone("100", "110"),
        max_width=Decimal("20"),
    )
    assert result.iou == Decimal("0")
    assert result.awarded_fraction == Decimal("0")
    assert result.reason_code == ReasonCode.INVALID_INPUT


@pytest.mark.parametrize(
    ("ref", "kwargs"),
    [
        (_zone("110", "100"), {"max_width": Decimal("10")}),
        (_zone("100", "100"), {"max_width": Decimal("10")}),
        (
            PriceZone.model_construct(low=Decimal("NaN"), high=Decimal("110")),
            {"max_width": Decimal("10")},
        ),
        (_zone("100", "110"), {"max_width": Decimal("0")}),
        (_zone("100", "110"), {"max_width": Decimal("-5")}),
        (
            _zone("100", "110"),
            {
                "max_width": Decimal("20"),
                "full_credit_iou": Decimal("0.25"),
                "partial_credit_iou": Decimal("0.50"),
            },
        ),
        (
            _zone("100", "110"),
            {
                "max_width": Decimal("20"),
                "partial_credit_fraction": Decimal("1"),
            },
        ),
        (
            _zone("100", "110"),
            {
                "max_width": Decimal("20"),
                "max_cluster_distance": Decimal("-1"),
            },
        ),
    ],
)
def test_invalid_scenario_config_raises_value_error(
    ref: PriceZone,
    kwargs: dict[str, Decimal],
) -> None:
    """Malformed scenario reference zones or invalid thresholds raise ValueError."""
    with pytest.raises(ValueError):
        evaluate_price_zone(_zone("100", "110"), ref, **kwargs)
