"""Map verified external identities to existing internal profile IDs."""

import re

from alembic import context, op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = context.config.attributes.get("test_schema", "insyte")
    if schema != "insyte" and not re.fullmatch(r"insyte_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid isolated test schema")
    op.add_column("user_profiles", sa.Column("auth_issuer", sa.String(512), nullable=True), schema=schema)
    op.add_column("user_profiles", sa.Column("auth_subject", sa.Uuid(), nullable=True), schema=schema)
    op.create_unique_constraint("uq_user_auth_identity", "user_profiles", ["auth_issuer", "auth_subject"], schema=schema)
    op.create_check_constraint("ck_user_auth_identity", "user_profiles",
                               "(auth_issuer IS NULL) = (auth_subject IS NULL)", schema=schema)


def downgrade() -> None:
    raise RuntimeError("Identity mappings require an explicit retention plan before removal.")
