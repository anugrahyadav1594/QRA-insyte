"""Persist assessment question state, exact scores, hint receipts and blueprints."""

import re

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = context.config.attributes.get("test_schema", "insyte")
    if schema != "insyte" and not re.fullmatch(r"insyte_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid isolated test schema")
    attempts = "assessment_attempts"
    op.add_column(attempts, sa.Column("blueprint", JSONB()), schema=schema)
    op.add_column(attempts, sa.Column("result", JSONB()), schema=schema)
    op.add_column(attempts, sa.Column("hint_receipts", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")), schema=schema)
    op.alter_column(attempts, "total_score", existing_type=sa.Numeric(5, 2), type_=sa.Numeric(), schema=schema)
    op.create_check_constraint("ck_attempt_documents", attempts, "(blueprint IS NULL OR jsonb_typeof(blueprint) = 'object') AND (result IS NULL OR jsonb_typeof(result) = 'object')", schema=schema)
    op.create_check_constraint("ck_attempt_hint_receipts", attempts, "jsonb_typeof(hint_receipts) = 'array' AND (blueprint IS NULL OR jsonb_array_length(hint_receipts) = hints_used)", schema=schema)
    op.create_check_constraint("ck_attempt_structured_result", attempts, "blueprint IS NULL OR ((result IS NOT NULL) = (status IN ('evaluated','completed')))", schema=schema)
    op.create_index("uq_active_assessment_attempt", attempts, ["user_id", "level_id"], unique=True,
                    postgresql_where=sa.text("blueprint IS NOT NULL AND status <> 'completed'"), schema=schema)

    op.add_column("attempt_cases", sa.Column("question_index", sa.Integer(), nullable=False, server_default="0"), schema=schema)
    op.add_column("attempt_cases", sa.Column("revealed_candle_index", sa.Integer(), nullable=False, server_default="-1"), schema=schema)
    op.create_check_constraint("ck_case_cursor", "attempt_cases", "question_index >= 0 AND revealed_candle_index >= -1", schema=schema)
    op.add_column("submissions", sa.Column("question_id", sa.String(64)), schema=schema)
    op.drop_constraint("uq_submission_case", "submissions", type_="unique", schema=schema)
    op.create_index("uq_submission_legacy_case", "submissions", ["attempt_case_id"], unique=True,
                    postgresql_where=sa.text("attempt_case_id IS NOT NULL AND question_id IS NULL"), schema=schema)
    op.create_index("uq_submission_question", "submissions", ["attempt_case_id", "question_id"], unique=True,
                    postgresql_where=sa.text("question_id IS NOT NULL"), schema=schema)
    op.create_check_constraint("ck_submission_question_target", "submissions",
                               "question_id IS NULL OR (attempt_case_id IS NOT NULL AND length(question_id) > 0)", schema=schema)

    op.drop_constraint("ck_version_publishable", "scenario_versions", type_="check", schema=schema)
    op.create_check_constraint(
        "ck_version_publishable", "scenario_versions",
        """status <> 'published' OR (
            published_at IS NOT NULL AND validation_status = 'validated' AND usage_rights_status = 'approved'
            AND jsonb_array_length(candles) > 0
            AND (COALESCE(provenance->'catalog_approval'->'uses' = '["tutorial"]'::jsonb, false)
                 OR (answer_key <> '{}'::jsonb AND grading_config <> '{}'::jsonb)))""",
        schema=schema,
    )
    op.execute(f"""
        CREATE FUNCTION {schema}.guard_assessment_blueprint() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF OLD.blueprint IS DISTINCT FROM NEW.blueprint OR
                (OLD.blueprint IS NOT NULL AND OLD.scenario_set_version <> NEW.scenario_set_version) THEN
                RAISE EXCEPTION 'Pinned assessment blueprints are immutable' USING ERRCODE = '23514';
            END IF;
            IF OLD.blueprint IS NOT NULL AND OLD.status <> NEW.status AND
                (OLD.status, NEW.status) NOT IN (('created','in_progress'), ('in_progress','submitted'),
                                               ('submitted','evaluated'), ('evaluated','completed')) THEN
                RAISE EXCEPTION 'Invalid orchestrated assessment status transition' USING ERRCODE = '23514';
            END IF;
            IF OLD.result IS NOT NULL AND ROW(OLD.result, OLD.total_score, OLD.passed,
                OLD.risk_budget_correct, OLD.risk_per_unit_correct, OLD.max_position_size_correct)
                IS DISTINCT FROM ROW(NEW.result, NEW.total_score, NEW.passed,
                NEW.risk_budget_correct, NEW.risk_per_unit_correct, NEW.max_position_size_correct) THEN
                RAISE EXCEPTION 'Evaluated assessment results are immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {schema}.guard_assessment_blueprint() FROM PUBLIC")
    op.execute(f"""CREATE TRIGGER guard_assessment_blueprint BEFORE UPDATE
        ON {schema}.assessment_attempts FOR EACH ROW EXECUTE FUNCTION {schema}.guard_assessment_blueprint()""")
    op.execute(f"""
        CREATE FUNCTION {schema}.guard_assessment_scenario_use() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM {schema}.assessment_attempts
                       WHERE id = NEW.attempt_id AND blueprint IS NOT NULL)
                AND NOT EXISTS (
                    SELECT 1 FROM {schema}.scenario_versions
                    WHERE id = NEW.scenario_version_id AND status = 'published'
                    AND provenance @> jsonb_build_object('catalog_approval',
                        jsonb_build_object('policy', 1, 'uses', jsonb_build_array('assessment')))
                ) THEN
                RAISE EXCEPTION 'Orchestrated cases require approved assessment use' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {schema}.guard_assessment_scenario_use() FROM PUBLIC")
    op.execute(f"""CREATE TRIGGER guard_assessment_scenario_use BEFORE INSERT OR UPDATE OF scenario_version_id, attempt_id
        ON {schema}.attempt_cases FOR EACH ROW EXECUTE FUNCTION {schema}.guard_assessment_scenario_use()""")


def downgrade() -> None:
    raise RuntimeError("Assessment answers and results require an explicit retention plan before removal.")
