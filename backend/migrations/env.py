from logging.config import fileConfig

from alembic import context

from app.config import MigrationSettings
from app.db import Base, create_database_engine
from app import models  # Register application metadata for autogeneration.

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    # Autogeneration must never propose dropping unrelated Supabase objects.
    if type_ == "schema":
        return name == models.SCHEMA
    if type_ == "table":
        return parent_names.get("schema_name") == models.SCHEMA and name in {
            table.name for table in target_metadata.tables.values()
        }
    return True


def configure(connection=None, **kwargs):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=context.config.attributes.get("test_schema", "public"),
        **kwargs,
    )


def run_migrations_offline() -> None:
    configure(
        url="postgresql+psycopg://",
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    supplied_connection = context.config.attributes.get("connection")
    if supplied_connection is not None:
        configure(connection=supplied_connection)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_database_engine(MigrationSettings())
    try:
        with engine.connect() as connection:
            configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
