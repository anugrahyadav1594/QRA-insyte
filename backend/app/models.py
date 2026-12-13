"""Server-only persistence models. Importing these models does not expose an API."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, Numeric, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

SCHEMA = "insyte"


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserProfile(Record, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        UniqueConstraint("auth_issuer", "auth_subject", name="uq_user_auth_identity"),
        CheckConstraint("(auth_issuer IS NULL) = (auth_subject IS NULL)", name="ck_user_auth_identity"),
        {"schema": SCHEMA},
    )
    auth_issuer: Mapped[str | None] = mapped_column(String(512))
    auth_subject: Mapped[UUID | None]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    progress: Mapped[list["LevelProgress"]] = relationship(back_populates="user")
    attempts: Mapped[list["AssessmentAttempt"]] = relationship(back_populates="user")


class LevelProgress(Record, Base):
    __tablename__ = "level_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "level_id", name="uq_progress_user_level"),
        CheckConstraint("level_id = 1", name="ck_progress_level"),
        CheckConstraint("state IN ('not_started','tutorial_in_progress','tutorial_completed','assessment_available','assessment_in_progress','graduated')", name="ck_progress_state"),
        CheckConstraint("current_stage BETWEEN 1 AND 6", name="ck_progress_stage"),
        CheckConstraint("best_score BETWEEN 0 AND 100", name="ck_progress_score"),
        CheckConstraint("completed_stages <@ ARRAY[1,2,3,4,5,6] AND array_position(completed_stages, NULL) IS NULL", name="ck_progress_stages"),
        CheckConstraint("tutorial_completed = (tutorial_completed_at IS NOT NULL)", name="ck_progress_completion_time"),
        CheckConstraint("graduated = (graduated_at IS NOT NULL)", name="ck_progress_graduation_time"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("insyte.user_profiles.id"))
    level_id: Mapped[int] = mapped_column(default=1, server_default="1")
    state: Mapped[str] = mapped_column(String(32), default="not_started", server_default="not_started")
    completed_stages: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default=text("'{}'::integer[]"))
    current_stage: Mapped[int | None]
    tutorial_completed: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    best_score: Mapped[Decimal | None] = mapped_column(Numeric())
    graduated: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    tutorial_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    graduated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    user: Mapped[UserProfile] = relationship(back_populates="progress")


class Scenario(Record, Base):
    __tablename__ = "scenarios"
    __table_args__ = {"schema": SCHEMA}
    versions: Mapped[list["ScenarioVersion"]] = relationship(back_populates="scenario")


class ScenarioVersion(Record, Base):
    __tablename__ = "scenario_versions"
    __table_args__ = (
        UniqueConstraint("scenario_id", "version", name="uq_scenario_version"),
        UniqueConstraint("id", "scenario_id", name="uq_version_scenario"),
        CheckConstraint("version > 0", name="ck_version_number"),
        CheckConstraint("status IN ('draft','published')", name="ck_version_status"),
        CheckConstraint("validation_status IN ('pending','validated','rejected')", name="ck_version_validation"),
        CheckConstraint("usage_rights_status IN ('pending','approved','rejected')", name="ck_version_rights"),
        CheckConstraint("jsonb_typeof(candles) = 'array'", name="ck_version_candles"),
        CheckConstraint("jsonb_typeof(provenance) = 'object' AND jsonb_typeof(answer_key) = 'object' AND jsonb_typeof(grading_config) = 'object'", name="ck_version_objects"),
        CheckConstraint("status <> 'published' OR (published_at IS NOT NULL AND validation_status = 'validated' AND usage_rights_status = 'approved' AND jsonb_array_length(candles) > 0 AND (COALESCE(provenance->'catalog_approval'->'uses' = '[\"tutorial\"]'::jsonb, false) OR (answer_key <> '{}'::jsonb AND grading_config <> '{}'::jsonb)))", name="ck_version_publishable"),
        {"schema": SCHEMA},
    )
    scenario_id: Mapped[UUID] = mapped_column(ForeignKey("insyte.scenarios.id"), index=True)
    version: Mapped[int]
    instrument: Mapped[str] = mapped_column(String(128))
    timeframe: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(512))
    provenance: Mapped[dict] = mapped_column(JSONB)
    usage_rights_status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    validation_status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default=text("'{}'::varchar[]"))
    candles: Mapped[list] = mapped_column(JSONB)
    answer_key: Mapped[dict] = mapped_column(JSONB)
    grading_config: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scenario: Mapped[Scenario] = relationship(back_populates="versions")


class ReplaySession(Record, Base):
    __tablename__ = "replay_sessions"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_replay_owner"),
        ForeignKeyConstraint(["user_id", "level_id"], ["insyte.level_progress.user_id", "insyte.level_progress.level_id"]),
        CheckConstraint("current_stage BETWEEN 1 AND 6", name="ck_replay_stage"),
        CheckConstraint("checkpoint >= 0 AND revealed_candle_index >= -1", name="ck_replay_position"),
        CheckConstraint("status IN ('active','completed','abandoned')", name="ck_replay_status"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(index=True)
    level_id: Mapped[int] = mapped_column(default=1, server_default="1")
    content_version: Mapped[str] = mapped_column(String(128))
    scenario_version_id: Mapped[UUID | None] = mapped_column(ForeignKey("insyte.scenario_versions.id"), index=True)
    current_stage: Mapped[int]
    checkpoint: Mapped[int] = mapped_column(default=0, server_default="0")
    revealed_candle_index: Mapped[int] = mapped_column(default=-1, server_default="-1")
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[LevelProgress] = relationship()
    scenario_version: Mapped[ScenarioVersion | None] = relationship()


class AssessmentAttempt(Record, Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        UniqueConstraint("id", "user_id", "level_id", name="uq_attempt_owner_level"),
        UniqueConstraint("id", "user_id", name="uq_attempt_owner"),
        ForeignKeyConstraint(["user_id", "level_id"], ["insyte.level_progress.user_id", "insyte.level_progress.level_id"]),
        CheckConstraint("status IN ('created','in_progress','submitted','evaluated','completed','invalidated')", name="ck_attempt_status"),
        CheckConstraint("total_score BETWEEN 0 AND 100", name="ck_attempt_score"),
        CheckConstraint("hints_used BETWEEN 0 AND 3", name="ck_attempt_hints"),
        CheckConstraint("(status IN ('evaluated','completed') AND total_score IS NOT NULL AND passed IS NOT NULL AND risk_budget_correct IS NOT NULL AND risk_per_unit_correct IS NOT NULL AND max_position_size_correct IS NOT NULL AND evaluated_at IS NOT NULL) OR (status NOT IN ('evaluated','completed') AND total_score IS NULL AND passed IS NULL AND risk_budget_correct IS NULL AND risk_per_unit_correct IS NULL AND max_position_size_correct IS NULL AND evaluated_at IS NULL)", name="ck_attempt_evaluation"),
        CheckConstraint("status <> 'completed' OR completed_at IS NOT NULL", name="ck_attempt_completed"),
        CheckConstraint("(blueprint IS NULL OR jsonb_typeof(blueprint) = 'object') AND (result IS NULL OR jsonb_typeof(result) = 'object')", name="ck_attempt_documents"),
        CheckConstraint("jsonb_typeof(hint_receipts) = 'array' AND (blueprint IS NULL OR jsonb_array_length(hint_receipts) = hints_used)", name="ck_attempt_hint_receipts"),
        CheckConstraint("blueprint IS NULL OR ((result IS NOT NULL) = (status IN ('evaluated','completed')))", name="ck_attempt_structured_result"),
        CheckConstraint(
            "reward_outcome IS NULL OR (status = 'completed' AND jsonb_typeof(reward_outcome) = 'object')",
            name="ck_attempt_reward_outcome",
        ),
        CheckConstraint(
            "(status = 'invalidated' AND blueprint IS NOT NULL AND submitted_at IS NOT NULL AND completed_at IS NULL "
            "AND invalidated_at IS NOT NULL AND invalidation_reason IS NOT NULL AND invalidation_reason = 'invalid_assessment_content') OR "
            "(status <> 'invalidated' AND invalidated_at IS NULL AND invalidation_reason IS NULL)",
            name="ck_attempt_invalidation",
        ),
        Index("uq_active_assessment_attempt", "user_id", "level_id", unique=True,
              postgresql_where=text("blueprint IS NOT NULL AND status NOT IN ('completed','invalidated')")),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("insyte.user_profiles.id"), index=True)
    level_id: Mapped[int] = mapped_column(default=1, server_default="1")
    status: Mapped[str] = mapped_column(String(16), default="created", server_default="created")
    scenario_set_version: Mapped[str] = mapped_column(String(128))
    total_score: Mapped[Decimal | None] = mapped_column(Numeric())
    blueprint: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    reward_outcome: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    hint_receipts: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    hints_used: Mapped[int] = mapped_column(default=0, server_default="0")
    passed: Mapped[bool | None]
    risk_budget_correct: Mapped[bool | None]
    risk_per_unit_correct: Mapped[bool | None]
    max_position_size_correct: Mapped[bool | None]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidation_reason: Mapped[str | None] = mapped_column(String(40))
    user: Mapped[UserProfile] = relationship(back_populates="attempts", overlaps="progress")
    progress: Mapped[LevelProgress] = relationship(overlaps="user,attempts")
    cases: Mapped[list["AttemptCase"]] = relationship(back_populates="attempt", order_by="AttemptCase.case_order")


class AttemptCase(Record, Base):
    __tablename__ = "attempt_cases"
    __table_args__ = (
        UniqueConstraint("attempt_id", "case_order", name="uq_case_position"),
        UniqueConstraint("id", "attempt_id", name="uq_case_attempt"),
        ForeignKeyConstraint(["scenario_version_id", "scenario_id"], ["insyte.scenario_versions.id", "insyte.scenario_versions.scenario_id"]),
        CheckConstraint("case_order BETWEEN 1 AND 3", name="ck_case_order"),
        CheckConstraint("status IN ('assigned','in_progress','submitted','evaluated')", name="ck_case_status"),
        CheckConstraint("NOT reused OR reuse_reason IS NOT NULL", name="ck_case_reuse"),
        CheckConstraint("question_index >= 0 AND revealed_candle_index >= -1", name="ck_case_cursor"),
        {"schema": SCHEMA},
    )
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("insyte.assessment_attempts.id"), index=True)
    case_order: Mapped[int]
    scenario_id: Mapped[UUID]
    scenario_version_id: Mapped[UUID] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(16), default="assigned", server_default="assigned")
    reused: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    reuse_reason: Mapped[str | None] = mapped_column(String(256))
    question_index: Mapped[int] = mapped_column(default=0, server_default="0")
    revealed_candle_index: Mapped[int] = mapped_column(default=-1, server_default="-1")
    attempt: Mapped[AssessmentAttempt] = relationship(back_populates="cases")
    scenario_version: Mapped[ScenarioVersion] = relationship()


class Submission(Record, Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_submission_idempotency"),
        UniqueConstraint("replay_session_id", "stage", "checkpoint", name="uq_submission_checkpoint"),
        Index("uq_submission_legacy_case", "attempt_case_id", unique=True,
              postgresql_where=text("attempt_case_id IS NOT NULL AND question_id IS NULL")),
        Index("uq_submission_question", "attempt_case_id", "question_id", unique=True,
              postgresql_where=text("question_id IS NOT NULL")),
        ForeignKeyConstraint(["replay_session_id", "user_id"], ["insyte.replay_sessions.id", "insyte.replay_sessions.user_id"]),
        ForeignKeyConstraint(["attempt_id", "user_id"], ["insyte.assessment_attempts.id", "insyte.assessment_attempts.user_id"]),
        ForeignKeyConstraint(["attempt_case_id", "attempt_id"], ["insyte.attempt_cases.id", "insyte.attempt_cases.attempt_id"]),
        CheckConstraint("(replay_session_id IS NOT NULL AND stage IS NOT NULL AND checkpoint IS NOT NULL AND attempt_id IS NULL AND attempt_case_id IS NULL) OR (replay_session_id IS NULL AND stage IS NULL AND checkpoint IS NULL AND attempt_id IS NOT NULL AND attempt_case_id IS NOT NULL)", name="ck_submission_target"),
        CheckConstraint("stage BETWEEN 1 AND 6 AND checkpoint >= 0", name="ck_submission_checkpoint"),
        CheckConstraint("length(idempotency_key) > 0", name="ck_submission_key"),
        CheckConstraint("question_id IS NULL OR (attempt_case_id IS NOT NULL AND length(question_id) > 0)", name="ck_submission_question_target"),
        CheckConstraint("jsonb_typeof(answer_payload) = 'object' AND (evaluation_result IS NULL OR jsonb_typeof(evaluation_result) = 'object')", name="ck_submission_payload"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("insyte.user_profiles.id"))
    replay_session_id: Mapped[UUID | None] = mapped_column(index=True)
    stage: Mapped[int | None]
    checkpoint: Mapped[int | None]
    attempt_id: Mapped[UUID | None] = mapped_column(index=True)
    attempt_case_id: Mapped[UUID | None]
    question_id: Mapped[str | None] = mapped_column(String(64))
    answer_payload: Mapped[dict] = mapped_column(JSONB)
    evaluation_result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    replay_session: Mapped[ReplaySession | None] = relationship(overlaps="attempt")
    attempt: Mapped[AssessmentAttempt | None] = relationship(overlaps="replay_session,case")
    case: Mapped[AttemptCase | None] = relationship(overlaps="attempt")


class XPTransaction(Record, Base):
    __tablename__ = "xp_transactions"
    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_xp_attempt"),
        UniqueConstraint("idempotency_key", name="uq_xp_key"),
        ForeignKeyConstraint(["attempt_id", "user_id", "level_id"], ["insyte.assessment_attempts.id", "insyte.assessment_attempts.user_id", "insyte.assessment_attempts.level_id"]),
        CheckConstraint("assessment_score BETWEEN 0 AND 100 AND previous_best_score BETWEEN 0 AND 100 AND new_best_score BETWEEN 0 AND 100", name="ck_xp_scores"),
        CheckConstraint("new_best_score >= previous_best_score AND xp_earned >= 0 AND xp_balance >= xp_earned", name="ck_xp_nonnegative"),
        CheckConstraint("xp_earned < 'Infinity'::numeric AND xp_balance < 'Infinity'::numeric", name="ck_xp_finite"),
        CheckConstraint("length(idempotency_key) > 0", name="ck_xp_key"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(index=True)
    level_id: Mapped[int] = mapped_column(default=1, server_default="1")
    attempt_id: Mapped[UUID]
    assessment_score: Mapped[Decimal] = mapped_column(Numeric())
    previous_best_score: Mapped[Decimal] = mapped_column(Numeric())
    new_best_score: Mapped[Decimal] = mapped_column(Numeric())
    xp_earned: Mapped[Decimal] = mapped_column(Numeric())
    xp_balance: Mapped[Decimal] = mapped_column(Numeric())
    idempotency_key: Mapped[str] = mapped_column(String(128))
    attempt: Mapped[AssessmentAttempt] = relationship()


class CodexUnlock(Record, Base):
    __tablename__ = "codex_unlocks"
    __table_args__ = (
        UniqueConstraint("user_id", "entry_id", name="uq_codex_user_entry"),
        ForeignKeyConstraint(["source_attempt_id", "user_id", "level_id"], ["insyte.assessment_attempts.id", "insyte.assessment_attempts.user_id", "insyte.assessment_attempts.level_id"]),
        CheckConstraint("entry_id = 'market-foundations'", name="ck_codex_entry"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID]
    entry_id: Mapped[str] = mapped_column(String(64), default="market-foundations", server_default="market-foundations")
    level_id: Mapped[int] = mapped_column(default=1, server_default="1")
    source_attempt_id: Mapped[UUID] = mapped_column(index=True)
    source_attempt: Mapped[AssessmentAttempt] = relationship()
