"""Internal scenario management. The caller owns the database transaction."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app import repositories
from app.auth import CurrentUser
from app.models import Scenario, ScenarioVersion
from app.schemas.scenarios import VisibleCandle
from app.services.candles import (
    CandleGap, CatalogError, ExpectedGap, validate_candles, validate_json,
)


class ScenarioUse(StrEnum):
    TUTORIAL = "tutorial"
    ASSESSMENT = "assessment"


@dataclass(frozen=True)
class PublicationReview:
    """Evidence references supplied by a trusted operator for this exact version."""

    version_id: UUID
    authenticity_reference: str
    rights_reference: str
    content_reference: str
    uses: tuple[ScenarioUse, ...]


@dataclass(frozen=True)
class ImportedDraft:
    scenario_id: UUID
    version_id: UUID
    version: int
    unexpected_gaps: tuple[CandleGap, ...]


@dataclass(frozen=True)
class Candidate:
    scenario_id: UUID
    version_id: UUID
    version: int
    reuse_reason: str | None = None


class InsufficientScenarios(CatalogError):
    def __init__(self, required: int, available: int):
        self.required, self.available = required, available
        super().__init__(f"Scenario pool has {available} eligible identities; {required} required")


def _label(value: object, name: str, limit: int = 512) -> str:
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise CatalogError(f"Missing or invalid {name}")
    return value.strip()


def _object(value: dict, name: str, *, required: bool = False) -> dict:
    if not isinstance(value, dict) or (required and not value):
        raise CatalogError(f"Missing or invalid {name}")
    try:
        serialized = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(serialized.encode("utf-8")) > 65_536 or "\\u0000" in serialized:
            raise ValueError
        return json.loads(serialized)
    except (TypeError, ValueError, RecursionError, OverflowError):
        raise CatalogError(f"Invalid {name}; expected a JSON object of at most 64 KiB") from None


def _tags(tags: tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(tags, (tuple, list)) or len(tags) > 32:
        raise CatalogError("Expected at most 32 tags")
    return tuple(dict.fromkeys(_label(tag, "tag", 64) for tag in tags))


def _approval_filter(use: ScenarioUse) -> dict:
    if not isinstance(use, ScenarioUse):
        raise CatalogError("Unsupported scenario use")
    return {"policy": 1, "uses": [use.value]}


class ScenarioCatalog:
    def __init__(self, session: Session):
        self.session = session

    def create_scenario(self) -> UUID:
        scenario = Scenario()
        repositories.store(self.session, scenario)
        return scenario.id

    def import_draft(
        self, scenario_id: UUID, payload: bytes, *, instrument: str, timeframe: str,
        source: str, provenance: dict, metadata: dict | None = None, tags: tuple[str, ...] = (),
        answer_key: dict | None = None, grading_config: dict | None = None,
        expected_gap: ExpectedGap | None = None,
    ) -> ImportedDraft:
        instrument = _label(instrument, "instrument", 128)
        source = _label(source, "source")
        provenance = _object(provenance, "provenance", required=True)
        _label(provenance.get("dataset_reference"), "dataset reference")
        metadata = _object({} if metadata is None else metadata, "metadata")
        answer_key = _object({} if answer_key is None else answer_key, "answer key")
        grading_config = _object({} if grading_config is None else grading_config, "grading configuration")
        tags = _tags(tags)
        validated = validate_json(payload, timeframe, expected_gap=expected_gap)
        if repositories.get_scenario(self.session, scenario_id, for_update=True) is None:
            raise CatalogError("Scenario identity not found")
        number = repositories.next_scenario_version(self.session, scenario_id)
        record = ScenarioVersion(
            scenario_id=scenario_id, version=number, instrument=instrument, timeframe=timeframe,
            source=source, provenance={"dataset": provenance, "metadata": metadata}, tags=list(tags),
            candles=validated.candles, answer_key=answer_key, grading_config=grading_config,
        )
        repositories.store(self.session, record)
        return ImportedDraft(scenario_id, record.id, number, validated.unexpected_gaps)

    def get_version(self, scenario_id: UUID, version: int) -> ScenarioVersion | None:
        """Private content for trusted code only, including drafts and confidential fields."""
        return repositories.get_scenario_version(self.session, scenario_id, version)

    def reject_draft(self, scenario_id: UUID, version: int, *,
                     category: str, review_reference: str) -> None:
        """Record a trusted rejection; revisions require a new draft version."""
        if category not in ("validation", "rights"):
            raise CatalogError("Unsupported review category")
        reference = _label(review_reference, "rejection review")
        record = repositories.get_scenario_version(self.session, scenario_id, version, for_update=True)
        if record is None or record.status != "draft":
            raise CatalogError("Rejection requires a draft")
        rejections = record.provenance.get("catalog_rejections", {})
        record.provenance = {**record.provenance, "catalog_rejections": {**rejections, category: reference}}
        if category == "rights":
            record.usage_rights_status = "rejected"
        else:
            record.validation_status = "rejected"
        self.session.flush()

    def publish(
        self, scenario_id: UUID, version: int, review: PublicationReview, *,
        expected_gap: ExpectedGap | None = None,
    ) -> None:
        """Trusted operation. Review evidence must be checked by the caller before use."""
        record = repositories.get_scenario_version(self.session, scenario_id, version, for_update=True)
        if record is None or record.status != "draft" or record.id != review.version_id:
            raise CatalogError("Publication requires a review for the selected draft")
        if record.validation_status == "rejected" or record.usage_rights_status == "rejected":
            raise CatalogError("Rejected drafts cannot be published")
        if not review.uses:
            raise CatalogError("At least one approved scenario use is required")
        uses = sorted({_approval_filter(use)["uses"][0] for use in review.uses})
        approval = {
            "policy": 1, "uses": uses,
            "authenticity_reference": _label(review.authenticity_reference, "authenticity approval"),
            "rights_reference": _label(review.rights_reference, "rights approval"),
            "content_reference": _label(review.content_reference, "content approval"),
        }
        _label(record.instrument, "instrument", 128)
        _label(record.source, "source")
        dataset = _object(record.provenance.get("dataset"), "provenance", required=True)
        _label(dataset.get("dataset_reference"), "dataset reference")
        _object(record.provenance.get("metadata"), "metadata")
        _tags(record.tags)
        requires_assessment_config = ScenarioUse.ASSESSMENT in uses
        _object(record.answer_key, "answer key", required=requires_assessment_config)
        _object(record.grading_config, "grading configuration", required=requires_assessment_config)
        if validate_candles(record.candles, record.timeframe, expected_gap=expected_gap).unexpected_gaps:
            raise CatalogError("Draft contains unresolved candle intervals")
        record.provenance = {**record.provenance, "catalog_approval": approval}
        record.usage_rights_status = "approved"
        record.validation_status = "validated"
        record.status = "published"
        record.published_at = datetime.now(timezone.utc)
        self.session.flush()

    def eligible(
        self, use: ScenarioUse, *, tags: tuple[str, ...] = (), metadata: dict | None = None,
        excluded: frozenset[UUID] = frozenset(), limit: int = 100,
    ) -> list[Candidate]:
        if type(limit) is not int or not 1 <= limit <= 1_000:
            raise CatalogError("Candidate limit must be between 1 and 1,000")
        return self._candidates(use, tags, metadata, excluded, None, limit)

    def _candidates(self, use, tags, metadata, excluded, only, limit) -> list[Candidate]:
        rows = repositories.catalog_candidates(
            self.session, approval=_approval_filter(use), tags=_tags(tags),
            metadata=_object({} if metadata is None else metadata, "metadata filter"),
            excluded=excluded, only=only, limit=limit,
        )
        return [Candidate(*row) for row in rows]

    def select_assessment_pool(
        self, *, previously_used: frozenset[UUID] = frozenset(), tags: tuple[str, ...] = (),
        metadata: dict | None = None, fallback_reason: str | None = None,
    ) -> list[Candidate]:
        """Find three distinct identities. Callers must persist any reuse reason with assignments."""
        reason = None if fallback_reason is None else _label(fallback_reason, "reuse reason", 128)
        picks = self.eligible(ScenarioUse.ASSESSMENT, tags=tags, metadata=metadata,
                              excluded=previously_used, limit=3)
        if len(picks) < 3 and reason is not None and previously_used:
            reused = self._candidates(ScenarioUse.ASSESSMENT, tags, metadata, frozenset(),
                                      previously_used, 3 - len(picks))
            picks.extend(Candidate(item.scenario_id, item.version_id, item.version, reason) for item in reused)
        if len(picks) != 3:
            raise InsufficientScenarios(3, len(picks))
        return picks


def visible_replay_candles(session: Session, user: CurrentUser, replay_id: UUID) -> list[VisibleCandle]:
    """Use the owner's persisted replay binding and reveal index. No caller-supplied range."""
    row = repositories.owned_replay_window(session, user.id, replay_id)
    if row is None:
        raise CatalogError("Replay content unavailable")
    index, candles, provenance, status, validation, rights = row
    approval = provenance.get("catalog_approval")
    if (status != "published" or validation != "validated" or rights != "approved"
            or not isinstance(approval, dict) or approval.get("policy") != 1
            or not isinstance(approval.get("uses"), list) or ScenarioUse.TUTORIAL not in approval["uses"]):
        raise CatalogError("Replay content unavailable")
    return project_revealed_prefix(candles, index)


def project_revealed_prefix(candles: list[dict], index: int) -> list[VisibleCandle]:
    """Only pass a reveal index read from an authorized persisted session or case."""
    if not -1 <= index < len(candles):
        raise CatalogError("Replay content unavailable")
    try:
        return [VisibleCandle.model_validate(candle) for candle in candles[:index + 1]]
    except ValidationError:
        raise CatalogError("Replay content unavailable") from None


def is_approved_for(record: ScenarioVersion, use: ScenarioUse) -> bool:
    approval = record.provenance.get("catalog_approval")
    return (record.status == "published" and record.validation_status == "validated"
            and record.usage_rights_status == "approved" and isinstance(approval, dict)
            and approval.get("policy") == 1 and isinstance(approval.get("uses"), list)
            and use.value in approval["uses"])
