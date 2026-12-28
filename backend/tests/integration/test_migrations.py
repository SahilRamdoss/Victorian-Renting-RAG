"""Runs a migration's upgrade() directly, in a temporary database of its own."""
import importlib.util
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from app.core.db import engine
from app.models import Base

VERSIONS = Path(__file__).parents[2] / "alembic" / "versions"
SCRATCH = "migration_scratch_test"


@pytest.fixture
def empty_database():
    admin = create_engine(engine.url, isolation_level="AUTOCOMMIT")
    drop = text(f"DROP DATABASE IF EXISTS {SCRATCH} WITH (FORCE)")
    with admin.connect() as conn:
        conn.execute(drop)
        conn.execute(text(f"CREATE DATABASE {SCRATCH}"))
    scratch = create_engine(engine.url.set(database=SCRATCH))
    yield scratch
    scratch.dispose()
    with admin.connect() as conn:
        conn.execute(drop)
    admin.dispose()


def load_migration():
    path = VERSIONS / "dc5b6546a8f2_update_models.py"
    spec = importlib.util.spec_from_file_location("migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def upgrade(database):
    with database.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            load_migration().upgrade()


def differences_from_models(database):
    with database.connect() as conn:
        return compare_metadata(MigrationContext.configure(conn), Base.metadata)


def test_migration_builds_an_empty_database_matching_the_models(empty_database):
    upgrade(empty_database)
    assert differences_from_models(empty_database) == []


def test_migration_leaves_an_app_created_database_alone(empty_database):
    with empty_database.begin() as conn:
        conn.execute(text("CREATE EXTENSION vector"))
    Base.metadata.create_all(empty_database)
    with empty_database.begin() as conn:
        conn.execute(text("INSERT INTO users (username, password_hash) VALUES ('u', 'h')"))

    upgrade(empty_database)

    with empty_database.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 1