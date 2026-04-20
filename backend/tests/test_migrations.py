"""Regression test for issue #4: ensure `alembic upgrade head` on a fresh DB
creates every table the app expects. A broken migration (empty bodies, missing
`create_table`, stale models not imported in env.py) will fail this.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


EXPECTED_TABLES = {
    "accounts",
    "anchors",
    "calendars",
    "notification_preferences",
    "tags",
    "anchor_tag_associations",
}

BACKEND_ROOT = Path(__file__).resolve().parent.parent
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_upgrade_head_creates_all_tables(monkeypatch):
    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "fresh.db"
        db_url = f"sqlite:///{db_path}"
        # env.py reads DATABASE_URL and overrides sqlalchemy.url with it —
        # point that at the temp DB so alembic writes here and not at
        # backend/halo.db.
        monkeypatch.setenv("DATABASE_URL", db_url)

        command.upgrade(_alembic_config(db_url), "head")

        engine = create_engine(db_url)
        tables = set(inspect(engine).get_table_names())
        engine.dispose()

    missing = EXPECTED_TABLES - tables
    assert not missing, f"migration head missing tables: {missing}"


def test_downgrade_base_drops_all_tables(monkeypatch):
    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "fresh.db"
        db_url = f"sqlite:///{db_path}"
        monkeypatch.setenv("DATABASE_URL", db_url)

        cfg = _alembic_config(db_url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")

        engine = create_engine(db_url)
        tables = set(inspect(engine).get_table_names())
        engine.dispose()

    leftover = tables & EXPECTED_TABLES
    assert not leftover, f"downgrade base left tables behind: {leftover}"
