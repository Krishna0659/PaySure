"""PostgreSQL-only migration helpers. Never connect to an arbitrary production URL."""

import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "c3d4e5f6a7b8"


def test_database_url():
    url = make_url(
        os.environ.get(
            "TEST_DATABASE_URL",
            "postgresql://paysure:paysure@127.0.0.1:5432/paysure_test",
        )
    )
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"127.0.0.1", "localhost", "postgres"}
        or not (url.database or "").startswith("paysure_test")
    ):
        raise RuntimeError(
            "TEST_DATABASE_URL must be a local PostgreSQL database named paysure_test*"
        )
    return url


def migrate(url, revision="head"):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["database_url"] = url.render_as_string(hide_password=False)
    command.upgrade(cfg, revision)


@contextmanager
def temporary_database():
    # Database name is generated here, never interpolated from user input.
    base = test_database_url()
    name = "paysure_test_migration_" + uuid.uuid4().hex
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name)
    engine = create_engine(url)
    try:
        yield url, engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
