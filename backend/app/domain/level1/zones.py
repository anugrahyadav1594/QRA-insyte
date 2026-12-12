"""Stage 3: Pure support/resistance price-zone overlap and validation.

Rules:
- IoU = intersection_length / union_length (Decimal-safe).
- Default credit thresholds (configurable per scenario version):
  >= 0.50 full credit, 0.25-0.49 partial, < 0.25 zero.
- Enforce scenario-specific maximum zone width and reaction-cluster distance.
"""

from decimal import Decimal

from app.domain.level1.contracts import PriceZone, ReasonCode, ZoneEvaluation


def _validate_reference_config(
    reference_zone: PriceZone,
    *,
    max_width: Decimal,
    full_credit_iou: Decimal,
    partial_credit_iou: Decimal,
    partial_credit_fraction: Decimal,
    reaction_cluster_anchor: Decimal | None,
    max_cluster_distance: Decimal | None,
) -> None:
    """Validate scenario-authored reference zone and scoring thresholds."""
    if not reference_zone.low.is_finite() or not reference_zone.high.is_finite():
        raise ValueError("Reference zone bounds must be finite")
    if reference_zone.low < 0 or reference_zone.high <= reference_zone.low:
        raise ValueError("Reference zone must satisfy 0 <= low < high")

    for name, val in (
        ("max_width", max_width),
        ("full_credit_iou", full_credit_iou),
        ("partial_credit_iou", partial_credit_iou),
        ("partial_credit_fraction", partial_credit_fraction),
    ):
        if not val.is_finite():
            raise ValueError(f"Zone parameter '{name}' must be finite")

    if max_width <= 0:
        raise ValueError("Zone parameter 'max_width' must be positive")
    if partial_credit_iou < 0 or full_credit_iou > 1 or partial_credit_iou >= full_credit_iou:
        raise ValueError(
            "IoU thresholds must satisfy 0 <= partial_credit_iou < full_credit_iou <= 1"
        )
    if partial_credit_fraction <= 0 or partial_credit_fraction >= 1:
        raise ValueError("Zone parameter 'partial_credit_fraction' must be in (0, 1)")

    if reaction_cluster_anchor is not None and (
        not reaction_cluster_anchor.is_finite() or reaction_cluster_anchor < 0
    ):
        raise ValueError("Zone parameter 'reaction_cluster_anchor' must be finite and non-negative")
    if max_cluster_distance is not None and (
        not max_cluster_distance.is_finite() or max_cluster_distance < 0
    ):
        raise ValueError("Zone parameter 'max_cluster_distance' must be finite and non-negative")


def _is_valid_learner_zone(zone: PriceZone) -> bool:
    """Return True when learner zone bounds are finite, non-negative, and strictly ordered."""
    return zone.low.is_finite() and zone.high.is_finite() and zone.low >= 0 and zone.high > zone.low


def _cluster_distance(
    learner_zone: PriceZone,
    reference_zone: PriceZone,
    reaction_cluster_anchor: Decimal | None,
) -> Decimal:
    """Return distance from learner zone to reaction anchor (or gap to reference zone)."""
    if reaction_cluster_anchor is not None:
        if learner_zone.low <= reaction_cluster_anchor <= learner_zone.high:
            return Decimal("0")
        return min(
            abs(reaction_cluster_anchor - learner_zone.low),
            abs(reaction_cluster_anchor - learner_zone.high),
        )

    gap = max(learner_zone.low, reference_zone.low) - min(learner_zone.high, reference_zone.high)
    return max(Decimal("0"), gap)


def evaluate_price_zone(
    learner_zone: PriceZone,
    reference_zone: PriceZone,
    *,
    max_width: Decimal,
    full_credit_iou: Decimal = Decimal("0.50"),
    partial_credit_iou: Decimal = Decimal("0.25"),
    partial_credit_fraction: Decimal = Decimal("0.50"),
    reaction_cluster_anchor: Decimal | None = None,
    max_cluster_distance: Decimal | None = None,
) -> ZoneEvaluation:
    """Score a learner price zone against an authored reference zone."""
    _validate_reference_config(
        reference_zone,
        max_width=max_width,
        full_credit_iou=full_credit_iou,
        partial_credit_iou=partial_credit_iou,
        partial_credit_fraction=partial_credit_fraction,
        reaction_cluster_anchor=reaction_cluster_anchor,
        max_cluster_distance=max_cluster_distance,
    )

    if not _is_valid_learner_zone(learner_zone):
        return ZoneEvaluation(
            iou=Decimal("0"),
            awarded_fraction=Decimal("0"),
            reason_code=ReasonCode.INVALID_INPUT,
        )

    learner_width = learner_zone.high - learner_zone.low
    reference_width = reference_zone.high - reference_zone.low

    intersection_low = max(learner_zone.low, reference_zone.low)
    intersection_high = min(learner_zone.high, reference_zone.high)
    intersection_length = max(Decimal("0"), intersection_high - intersection_low)
    union_length = learner_width + reference_width - intersection_length
    iou = intersection_length / union_length

    if learner_width > max_width:
        return ZoneEvaluation(
            iou=iou,
            awarded_fraction=Decimal("0"),
            reason_code=ReasonCode.OUTSIDE_TOLERANCE,
        )

    if max_cluster_distance is not None:
        distance = _cluster_distance(learner_zone, reference_zone, reaction_cluster_anchor)
        if distance > max_cluster_distance:
            return ZoneEvaluation(
                iou=iou,
                awarded_fraction=Decimal("0"),
                reason_code=ReasonCode.OUTSIDE_TOLERANCE,
            )

    if learner_zone.low == reference_zone.low and learner_zone.high == reference_zone.high:
        return ZoneEvaluation(
            iou=Decimal("1"),
            awarded_fraction=Decimal("1"),
            reason_code=ReasonCode.EXACT_MATCH,
        )

    if iou >= full_credit_iou:
        return ZoneEvaluation(
            iou=iou,
            awarded_fraction=Decimal("1"),
            reason_code=ReasonCode.WITHIN_TOLERANCE,
        )

    if iou >= partial_credit_iou:
        return ZoneEvaluation(
            iou=iou,
            awarded_fraction=partial_credit_fraction,
            reason_code=ReasonCode.WITHIN_TOLERANCE,
        )

    return ZoneEvaluation(
        iou=iou,
        awarded_fraction=Decimal("0"),
        reason_code=ReasonCode.OUTSIDE_TOLERANCE,
    )
