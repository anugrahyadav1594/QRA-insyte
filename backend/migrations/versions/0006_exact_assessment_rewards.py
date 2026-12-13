"""Preserve exact scores and store immutable assessment reward receipts."""

import re

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = context.config.attributes.get("test_schema", "insyte")
    if schema != "insyte" and not re.fullmatch(r"insyte_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid isolated test schema")

    op.alter_column("level_progress", "best_score", existing_type=sa.Numeric(5, 2), type_=sa.Numeric(), schema=schema)
    for column in ("assessment_score", "previous_best_score", "new_best_score", "xp_earned", "xp_balance"):
        precision = 12 if column in ("xp_earned", "xp_balance") else 5
        op.alter_column("xp_transactions", column, existing_type=sa.Numeric(precision, 2), type_=sa.Numeric(), schema=schema)
    # Without a typmod PostgreSQL NUMERIC can also store infinity. Validate new
    # writes while retaining any malformed historical rows for audit.
    op.create_check_constraint(
        "ck_xp_finite", "xp_transactions",
        "xp_earned < 'Infinity'::numeric AND xp_balance < 'Infinity'::numeric",
        schema=schema, postgresql_not_valid=True,
    )

    op.add_column("assessment_attempts", sa.Column("reward_outcome", JSONB()), schema=schema)
    op.create_check_constraint(
        "ck_attempt_reward_outcome", "assessment_attempts",
        "reward_outcome IS NULL OR (status = 'completed' AND jsonb_typeof(reward_outcome) = 'object')",
        schema=schema,
    )
    op.execute(f"""
        CREATE FUNCTION {schema}.guard_assessment_rewards() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF OLD.reward_outcome IS NOT NULL AND
               (OLD.reward_outcome IS DISTINCT FROM NEW.reward_outcome OR
                OLD.completed_at IS DISTINCT FROM NEW.completed_at) THEN
                RAISE EXCEPTION 'Finalized assessment rewards are immutable' USING ERRCODE = '23514';
            END IF;
            IF (OLD.reward_outcome IS NULL AND NEW.reward_outcome IS NOT NULL) OR
               (OLD.blueprint IS NOT NULL AND OLD.status <> 'completed' AND NEW.status = 'completed') THEN
                IF OLD.status <> 'evaluated' OR NEW.status <> 'completed' OR NEW.reward_outcome IS NULL OR NOT EXISTS (
                    SELECT 1 FROM {schema}.xp_transactions AS ledger
                    WHERE ledger.attempt_id = NEW.id AND ledger.user_id = NEW.user_id AND ledger.level_id = NEW.level_id
                    AND ledger.assessment_score = NEW.total_score
                    AND NEW.reward_outcome->>'attempt_id' = NEW.id::text
                    AND (NEW.reward_outcome->>'score')::numeric = ledger.assessment_score
                    AND (NEW.reward_outcome->>'previous_best')::numeric = ledger.previous_best_score
                    AND (NEW.reward_outcome->>'best_score')::numeric = ledger.new_best_score
                    AND (NEW.reward_outcome->>'xp_earned')::numeric = ledger.xp_earned
                    AND (NEW.reward_outcome->>'xp_balance')::numeric = ledger.xp_balance
                ) THEN
                    RAISE EXCEPTION 'Assessment completion requires matching reward records' USING ERRCODE = '23514';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {schema}.guard_assessment_rewards() FROM PUBLIC")
    op.execute(f"""CREATE TRIGGER guard_assessment_rewards BEFORE UPDATE ON {schema}.assessment_attempts
        FOR EACH ROW EXECUTE FUNCTION {schema}.guard_assessment_rewards()""")


def downgrade() -> None:
    raise RuntimeError("Exact reward amounts require an explicit retention plan before removal.")
