"""Record terminal invalid assessments and prevent new rewards from using them."""

import re

from alembic import context, op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = context.config.attributes.get("test_schema", "insyte")
    if schema != "insyte" and not re.fullmatch(r"insyte_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid isolated test schema")
    table = "assessment_attempts"
    op.add_column(table, sa.Column("invalidated_at", sa.DateTime(timezone=True)), schema=schema)
    op.add_column(table, sa.Column("invalidation_reason", sa.String(40)), schema=schema)
    op.drop_constraint("ck_attempt_status", table, type_="check", schema=schema)
    op.create_check_constraint(
        "ck_attempt_status", table,
        "status IN ('created','in_progress','submitted','evaluated','completed','invalidated')", schema=schema,
    )
    op.create_check_constraint(
        "ck_attempt_invalidation", table,
        "(status = 'invalidated' AND blueprint IS NOT NULL AND submitted_at IS NOT NULL AND completed_at IS NULL "
        "AND invalidated_at IS NOT NULL AND invalidation_reason IS NOT NULL AND invalidation_reason = 'invalid_assessment_content') OR "
        "(status <> 'invalidated' AND invalidated_at IS NULL AND invalidation_reason IS NULL)",
        schema=schema,
    )
    op.drop_index("uq_active_assessment_attempt", table_name=table, schema=schema)
    op.create_index("uq_active_assessment_attempt", table, ["user_id", "level_id"], unique=True,
                    postgresql_where=sa.text("blueprint IS NOT NULL AND status NOT IN ('completed','invalidated')"),
                    schema=schema)
    op.execute(f"""
        CREATE OR REPLACE FUNCTION {schema}.guard_assessment_blueprint() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF OLD.blueprint IS DISTINCT FROM NEW.blueprint OR
                (OLD.blueprint IS NOT NULL AND OLD.scenario_set_version <> NEW.scenario_set_version) THEN
                RAISE EXCEPTION 'Pinned assessment blueprints are immutable' USING ERRCODE = '23514';
            END IF;
            IF OLD.status = 'invalidated' AND OLD IS DISTINCT FROM NEW THEN
                RAISE EXCEPTION 'Invalidated assessments are immutable' USING ERRCODE = '23514';
            END IF;
            IF NEW.status = 'invalidated' AND OLD.status <> 'invalidated' AND
               (OLD.status <> 'submitted' OR OLD.blueprint IS NULL OR
                EXISTS (SELECT 1 FROM {schema}.xp_transactions WHERE attempt_id = OLD.id) OR
                EXISTS (SELECT 1 FROM {schema}.codex_unlocks WHERE source_attempt_id = OLD.id)) THEN
                RAISE EXCEPTION 'Only unrewarded submitted assessments can be invalidated' USING ERRCODE = '23514';
            END IF;
            IF OLD.blueprint IS NOT NULL AND OLD.status <> NEW.status AND
                (OLD.status, NEW.status) NOT IN (('created','in_progress'), ('in_progress','submitted'),
                ('submitted','evaluated'), ('evaluated','completed'), ('submitted','invalidated')) THEN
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
    op.execute(f"""
        CREATE FUNCTION {schema}.reject_invalidated_assessment_reward() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE attempt_state text;
        BEGIN
            SELECT status INTO attempt_state FROM {schema}.assessment_attempts
            WHERE id = (to_jsonb(NEW)->>TG_ARGV[0])::uuid FOR UPDATE;
            IF attempt_state = 'invalidated' THEN
                RAISE EXCEPTION 'Invalidated assessments cannot receive rewards' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {schema}.reject_invalidated_assessment_reward() FROM PUBLIC")
    for destination, field in (("xp_transactions", "attempt_id"), ("codex_unlocks", "source_attempt_id")):
        op.execute(f"""CREATE TRIGGER reject_invalidated_assessment_reward BEFORE INSERT ON {schema}.{destination}
            FOR EACH ROW EXECUTE FUNCTION {schema}.reject_invalidated_assessment_reward('{field}')""")


def downgrade() -> None:
    raise RuntimeError("Invalidated assessments require an explicit retention plan before removal.")
