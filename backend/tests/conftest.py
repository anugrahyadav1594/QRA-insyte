import os
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import create_database_engine


@contextmanager
def isolated_storage_engine(revision="head"):
    if os.getenv("INSYTE_RUN_DB_TESTS") != "1":
        pytest.skip("Set INSYTE_RUN_DB_TESTS=1 to run isolated PostgreSQL tests")
    engine = create_database_engine(Settings())
    schema = "insyte_test_" + uuid4().hex
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            config.attributes.update(connection=connection, test_schema=schema)
            command.upgrade(config, revision)
        yield engine.execution_options(schema_translate_map={"insyte": schema}), schema
    finally:
        # The name is generated here and never read from a user/database setting.
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


@pytest.fixture(scope="session")
def storage_engine():
    with isolated_storage_engine() as storage:
        yield storage


@pytest.fixture
def db(storage_engine):
    engine, _ = storage_engine
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
