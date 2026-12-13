"""Require atomic reward completion and retain terminal assessment history."""

import re

from alembic import context, op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = context.config.attributes.get("test_schema", "insyte")
    if schema != "insyte" and not re.fullmatch(r"insyte_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid isolated test schema")
    op.execute(f"""
        CREATE OR REPLACE FUNCTION {schema}.reject_invalidated_assessment_reward() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE parent {schema}.assessment_attempts%ROWTYPE;
        BEGIN
            SELECT * INTO parent FROM {schema}.assessment_attempts
            WHERE id = (to_jsonb(NEW)->>TG_ARGV[0])::uuid FOR UPDATE;
            IF parent.status = 'invalidated' THEN
                RAISE EXCEPTION 'Invalidated assessments cannot receive rewards' USING ERRCODE = '23514';
            END IF;
            IF parent.status IS DISTINCT FROM 'evaluated' OR parent.blueprint IS NULL
                OR parent.result IS NULL OR parent.evaluated_at IS NULL OR parent.total_score IS NULL
                OR parent.user_id IS DISTINCT FROM NEW.user_id OR parent.level_id IS DISTINCT FROM NEW.level_id THEN
                RAISE EXCEPTION 'Rewards require an eligible evaluated assessment' USING ERRCODE = '23514';
            END IF;
            IF TG_TABLE_NAME = 'xp_transactions' THEN
                IF NEW.assessment_score IS DISTINCT FROM parent.total_score THEN
                    RAISE EXCEPTION 'XP requires the evaluated assessment score' USING ERRCODE = '23514';
                END IF;
            ELSIF (parent.total_score >= 80 AND parent.passed AND parent.risk_budget_correct
                AND parent.risk_per_unit_correct AND parent.max_position_size_correct) IS NOT TRUE THEN
                RAISE EXCEPTION 'Codex unlock requires a qualifying assessment' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;

        CREATE FUNCTION {schema}.require_reward_completion() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE receipt jsonb;
        BEGIN
            SELECT reward_outcome INTO receipt FROM {schema}.assessment_attempts
            WHERE id = (to_jsonb(NEW)->>TG_ARGV[0])::uuid AND status = 'completed';
            IF receipt IS NULL OR (TG_TABLE_NAME = 'codex_unlocks'
                AND (receipt->'market_foundations_unlocked_this_attempt') IS DISTINCT FROM 'true'::jsonb) THEN
                RAISE EXCEPTION 'Rewards must be committed with assessment completion' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;

        CREATE FUNCTION {schema}.protect_terminal_assessment() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF OLD.status IN ('completed', 'invalidated') THEN
                IF TG_OP = 'DELETE' OR OLD IS DISTINCT FROM NEW THEN
                    RAISE EXCEPTION 'Terminal assessment history is immutable' USING ERRCODE = '23514';
                END IF;
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$;

        CREATE FUNCTION {schema}.protect_terminal_assessment_children() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE old_parent uuid;
        DECLARE new_parent uuid;
        DECLARE parent_state text;
        BEGIN
            IF TG_OP <> 'INSERT' THEN old_parent := OLD.attempt_id; END IF;
            IF TG_OP <> 'DELETE' THEN new_parent := NEW.attempt_id; END IF;
            FOR parent_state IN SELECT status FROM {schema}.assessment_attempts
                WHERE id IN (old_parent, new_parent) ORDER BY id FOR UPDATE
            LOOP
                IF parent_state IN ('completed', 'invalidated') THEN
                    RAISE EXCEPTION 'Terminal assessment history is immutable' USING ERRCODE = '23514';
                END IF;
            END LOOP;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$;
    """)
    for function in ("require_reward_completion", "protect_terminal_assessment", "protect_terminal_assessment_children"):
        op.execute(f"REVOKE ALL ON FUNCTION {schema}.{function}() FROM PUBLIC")
    for table, field in (("xp_transactions", "attempt_id"), ("codex_unlocks", "source_attempt_id")):
        op.execute(f"""CREATE CONSTRAINT TRIGGER require_reward_completion AFTER INSERT ON {schema}.{table}
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {schema}.require_reward_completion('{field}')""")
    op.execute(f"""CREATE TRIGGER protect_terminal_assessment BEFORE UPDATE OR DELETE ON {schema}.assessment_attempts
        FOR EACH ROW EXECUTE FUNCTION {schema}.protect_terminal_assessment()""")
    for table in ("attempt_cases", "submissions"):
        op.execute(f"""CREATE TRIGGER protect_terminal_assessment_children BEFORE INSERT OR UPDATE OR DELETE ON {schema}.{table}
            FOR EACH ROW EXECUTE FUNCTION {schema}.protect_terminal_assessment_children()""")


def downgrade() -> None:
    raise RuntimeError("Removing assessment integrity protections requires an explicit rollback plan.")
