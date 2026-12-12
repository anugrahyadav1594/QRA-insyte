"""Synthetic fixtures for validation and isolated schemas only. No market data."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import ReplaySession, Scenario, ScenarioVersion
from app.services.candles import CatalogError, MAX_BYTES, MAX_CANDLES, read_candle_file, validate_json
from app.services.scenarios import (
    InsufficientScenarios, PublicationReview, ScenarioCatalog, ScenarioUse, visible_replay_candles,
)
from test_storage import attempt, case, user_progress, version


def candle(timestamp="2020-01-03T09:00:00Z", **overrides):
    return {"timestamp": timestamp, "open": "1.123456789012345678", "high": 3, "low": 1,
            "close": 2, "volume": 0, **overrides}


def payload(*rows):
    return json.dumps(list(rows)).encode()


def import_draft(catalog, identity=None, **overrides):
    options = dict(payload=payload(candle(), candle("2020-01-03T09:01:00Z")),
                   instrument="SYNTHETIC_TEST_ONLY", timeframe="1m", source="Synthetic unit test",
                   provenance={"dataset_reference": "synthetic-test-fixture"},
                   tags=("structure",), metadata={"fixture": True},
                   answer_key={"test_only": "private-answer"},
                   grading_config={"test_only": "private-grading"})
    return catalog.import_draft(identity or catalog.create_scenario(), **{**options, **overrides})


def review(draft, *uses):
    return PublicationReview(draft.version_id, "test-authenticity", "test-rights", "test-content",
                             uses or (ScenarioUse.ASSESSMENT, ScenarioUse.TUTORIAL))


def publish(catalog, draft, *uses):
    catalog.publish(draft.scenario_id, draft.version, review(draft, *uses))
    return draft


def test_file_import_preserves_decimal_and_normalizes_offset(tmp_path):
    fixture = tmp_path / "synthetic-test.json"
    fixture.write_bytes(payload(candle("2020-01-03T10:00:00+01:00")))
    result = validate_json(read_candle_file(fixture), "1m")
    assert result.candles == [{**candle(), "high": "3", "low": "1", "close": "2", "volume": "0"}]
    assert not result.unexpected_gaps


@pytest.mark.parametrize("data,match", [
    (b"[", "Malformed"), (b"[]", "candle array"), (b"{}", "candle array"),
    (b"\xff", "Malformed"), (b'[{"open": 1, "open": 2}]', "Duplicate JSON"),
    (payload({"timestamp": "2020-01-03T09:00:00Z"}), "six OHLCV"),
    (payload(candle(open=True)), "invalid open"), (payload(candle(low="NaN")), "invalid low"),
    (payload(candle(high=float("inf"))), "invalid high"),
    (payload(candle(close="1e9999999999999999999999")), "invalid close"),
    (payload(candle(high=1)), "OHLC"), (payload(candle(low=2)), "OHLC"),
    (payload(candle(low=0)), "positive"), (payload(candle(volume=-1)), "non-negative"),
    (payload(candle("2020-01-03T09:00:00")), "invalid timestamp"),
    (payload(candle("2020-01-03T09:00:00+01:60")), "invalid timestamp"),
    (payload(candle("2020-02-30T09:00:00Z")), "invalid timestamp"),
    (payload(candle(), candle("2020-01-03T10:00:00+01:00")), "duplicates"),
    (payload(candle(), candle("2020-01-03T08:59:00Z")), "timestamps must increase"),
    (b" " * (MAX_BYTES + 1), "4 MiB"),
    (payload(*([{}] * (MAX_CANDLES + 1))), "20,000"),
])
def test_invalid_candles(data, match):
    with pytest.raises(CatalogError, match=match):
        validate_json(data, "1m")


def test_timeframe_and_expected_closure():
    data = payload(candle(), candle("2020-01-06T09:00:00Z"), candle("2020-01-06T09:02:00Z"))
    with pytest.raises(CatalogError, match="Unsupported timeframe|Unsupported candle timeframe"):
        validate_json(data, "tick")
    report = validate_json(data, "1m")
    assert len(report.unexpected_gaps) == 2
    reviewed_closure = report.unexpected_gaps[0]
    report = validate_json(data, "1m", expected_gap=lambda gap: gap == reviewed_closure)
    assert len(report.unexpected_gaps) == 1
    assert report.unexpected_gaps[0].following - report.unexpected_gaps[0].previous == timedelta(minutes=2)


def test_import_draft_keeps_review_pending(db):
    catalog = ScenarioCatalog(db)
    with pytest.raises(CatalogError, match="dataset reference"):
        import_draft(catalog, provenance={"note": "test"})
    draft = import_draft(catalog)
    record = catalog.get_version(draft.scenario_id, 1)
    assert (record.status, record.validation_status, record.usage_rights_status) == ("draft", "pending", "pending")
    assert record.provenance["dataset"]["dataset_reference"] == "synthetic-test-fixture"
    assert record.source == "Synthetic unit test"
    assert catalog.eligible(ScenarioUse.ASSESSMENT) == []


@pytest.mark.parametrize("change,match", [
    ({"rights_reference": " "}, "rights approval"),
    ({"authenticity_reference": ""}, "authenticity approval"),
    ({"content_reference": ""}, "content approval"),
    ({"version_id": uuid4()}, "selected draft"),
    ({"uses": ()}, "approved scenario use"),
])
def test_publishing_requires_explicit_scoped_review(db, change, match):
    catalog = ScenarioCatalog(db)
    draft = import_draft(catalog)
    with pytest.raises(CatalogError, match=match):
        catalog.publish(draft.scenario_id, 1, replace(review(draft), **change))
    assert catalog.get_version(draft.scenario_id, 1).status == "draft"


def test_invalid_draft_cannot_publish(db):
    catalog = ScenarioCatalog(db)
    draft = import_draft(catalog, payload=payload(candle(), candle("2020-01-06T09:00:00Z")))
    with pytest.raises(CatalogError, match="unresolved"):
        publish(catalog, draft)
    gap, = draft.unexpected_gaps
    catalog.publish(draft.scenario_id, 1, review(draft), expected_gap=lambda item: item == gap)
    assert catalog.get_version(draft.scenario_id, 1).status == "published"


def test_rejected_rights_and_missing_configuration_block_publish(db):
    catalog = ScenarioCatalog(db)
    draft = import_draft(catalog, answer_key=None)
    with pytest.raises(CatalogError, match="answer key"):
        publish(catalog, draft)
    catalog.reject_draft(draft.scenario_id, 1, category="rights", review_reference="test-rejection")
    record = catalog.get_version(draft.scenario_id, 1)
    assert record.usage_rights_status == "rejected"
    assert record.provenance["catalog_rejections"] == {"rights": "test-rejection"}
    with pytest.raises(CatalogError, match="Rejected drafts"):
        publish(catalog, draft)


def test_versioning_preserves_pinned_replay_and_case_and_database_guards(db):
    catalog = ScenarioCatalog(db)
    first = publish(catalog, import_draft(catalog))
    record = catalog.get_version(first.scenario_id, 1)
    user, _ = user_progress(db)
    replay = ReplaySession(user_id=user.id, content_version="test", current_stage=1,
                           scenario_version_id=first.version_id)
    db.add(replay)
    assignment = case(db, attempt(db, user), record)
    second = publish(catalog, import_draft(catalog, first.scenario_id, payload=payload(candle(close=3))))
    assert second.version == 2
    assert catalog.eligible(ScenarioUse.ASSESSMENT)[0].version_id == second.version_id
    assert replay.scenario_version_id == assignment.scenario_version_id == first.version_id
    assert assignment.scenario_version.candles[0]["close"] == "2"
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(update(ScenarioVersion).where(ScenarioVersion.id == first.version_id).values(tags=["changed"]))
    third = import_draft(catalog, first.scenario_id)
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(update(ScenarioVersion).where(ScenarioVersion.id == third.version_id).values(version=2))


def test_catalog_filters_and_explicit_fallback(db):
    catalog = ScenarioCatalog(db)
    drafts = [publish(catalog, import_draft(catalog)) for _ in range(3)]
    publish(catalog, import_draft(catalog), ScenarioUse.TUTORIAL)
    publish(catalog, import_draft(catalog, tags=("other",)))
    import_draft(catalog)
    version(db)  # Legacy published sentinel does not carry the catalog review marker.
    filters = {"tags": ("structure",), "metadata": {"fixture": True}}
    previous = frozenset({drafts[0].scenario_id})
    assert catalog.eligible(ScenarioUse.ASSESSMENT, tags=("structure",), metadata={"fixture": False}) == []
    assert len(catalog.eligible(ScenarioUse.ASSESSMENT, excluded=previous, **filters)) == 2
    with pytest.raises(InsufficientScenarios) as error:
        catalog.select_assessment_pool(previously_used=previous, **filters)
    assert (error.value.available, error.value.required) == (2, 3)
    picks = catalog.select_assessment_pool(previously_used=previous, fallback_reason="pool exhausted", **filters)
    assert {item.scenario_id for item in picks} == {draft.scenario_id for draft in drafts}
    assert [item.reuse_reason for item in picks] == [None, None, "pool exhausted"]


def test_replay_visibility_is_owner_scoped_and_allowlisted(db):
    catalog = ScenarioCatalog(db)
    draft = publish(catalog, import_draft(catalog))
    future_draft = import_draft(catalog, draft.scenario_id)
    user, _ = user_progress(db)
    replay = ReplaySession(user_id=user.id, content_version="test", current_stage=1,
                           scenario_version_id=draft.version_id, revealed_candle_index=-1)
    db.add(replay)
    db.flush()
    assert visible_replay_candles(db, CurrentUser(user.id), replay.id) == []
    replay.revealed_candle_index = 0
    db.flush()
    visible, = visible_replay_candles(db, CurrentUser(user.id), replay.id)
    assert visible.model_dump() == validate_json(payload(candle()), "1m").candles[0]
    with pytest.raises(CatalogError, match="unavailable"):
        visible_replay_candles(db, CurrentUser(uuid4()), replay.id)
    replay.scenario_version_id = future_draft.version_id
    db.flush()
    with pytest.raises(CatalogError, match="unavailable"):
        visible_replay_candles(db, CurrentUser(user.id), replay.id)


def test_catalog_rollback_leaves_no_published_content(db):
    catalog = ScenarioCatalog(db)
    with pytest.raises(RuntimeError), db.begin_nested():
        draft = publish(catalog, import_draft(catalog))
        raise RuntimeError("test rollback")
    assert db.get(Scenario, draft.scenario_id) is None
    assert catalog.eligible(ScenarioUse.TUTORIAL) == []


def test_concurrent_imports_allocate_distinct_versions(storage_engine):
    engine, _ = storage_engine
    with Session(engine) as session, session.begin():
        identity = ScenarioCatalog(session).create_scenario()

    def allocate(_):
        with Session(engine) as session, session.begin():
            return import_draft(ScenarioCatalog(session), identity).version

    with ThreadPoolExecutor(max_workers=3) as workers:
        assert sorted(workers.map(allocate, range(3))) == [1, 2, 3]
    with Session(engine) as session:
        assert len(session.scalars(select(ScenarioVersion).where(ScenarioVersion.scenario_id == identity)).all()) == 3


def test_catalog_tables_are_private(storage_engine):
    engine, schema = storage_engine
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT c.relrowsecurity, EXISTS (
                SELECT 1 FROM pg_roles r
                WHERE r.rolname IN ('anon', 'authenticated', 'service_role')
                    AND has_table_privilege(r.oid, c.oid, 'SELECT')
            ) AS api_can_read
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = :schema AND c.relname IN ('scenarios', 'scenario_versions')
        """), {"schema": schema}).all()
    assert rows == [(True, False), (True, False)]
