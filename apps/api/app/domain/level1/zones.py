"""Stage 3: Pure support/resistance price-zone overlap and validation.

Rules:
- IoU = intersection_length / union_length (Decimal-safe).
- Default credit thresholds (configurable per scenario version):
  >= 0.50 full credit, 0.25-0.49 partial, < 0.25 zero.
- Enforce scenario-specific maximum zone width and reaction-cluster distance.
"""

from decimal import Decimal

from app.domain.level1.contracts import PriceZone, ZoneEvaluation


def evaluate_price_zone(
    learner_zone: PriceZone,
    reference_zone: PriceZone,
    *,
    max_width: Decimal,
    full_credit_iou: Decimal = Decimal("0.50"),
    partial_credit_iou: Decimal = Decimal("0.25"),
) -> ZoneEvaluation:
    """Score a learner price zone against an authored reference zone."""
    raise NotImplementedError("Price zone evaluation is not implemented yet")
