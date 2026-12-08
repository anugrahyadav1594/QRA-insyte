"""Create private application storage without touching existing public tables."""

from pathlib import Path
import re

from alembic import context, op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Test schemas are pre-created by the test fixture and have separate history.
    test_schema = context.config.attributes.get("test_schema")
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    if test_schema is not None:
        if not re.fullmatch(r"insyte_test_[0-9a-f]{32}", test_schema):
            raise ValueError("Invalid isolated test schema")
        sql = sql.replace("CREATE SCHEMA insyte;", "")
        sql = re.sub(r"\binsyte\b", test_schema, sql)
    op.execute(sql)


def downgrade() -> None:
    raise RuntimeError("Application storage downgrade requires an explicit data retention plan.")
