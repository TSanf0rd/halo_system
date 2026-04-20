"""Shared test fixtures: engine, session, client, sample data, event bus reset.

Schema setup runs the real Alembic migrations (`upgrade head`) once per test
session so tests exercise the same path as production (`scripts/prestart.sh`,
`scripts/dev.sh`). Per-test isolation is achieved with a SAVEPOINT-based
transactional fixture — every test sees a fresh empty DB, and any writes are
rolled back at teardown. See issue #5 for context.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from fastapi.testclient import TestClient

from backend.db.engine import get_db
from backend.events.bus import bus
from backend.main import app

# Import all models so SQLModel.metadata knows every table.
# Still needed even though migrations drive the schema — some service code
# and fixtures touch model metadata directly.
import backend.models  # noqa: F401


BACKEND_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Engine & session fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(name="engine", scope="session")
def fixture_engine():
    """Session-scoped in-memory SQLite engine with schema built by Alembic.

    Running `alembic upgrade head` here — the same call `prestart.sh` makes in
    production — means any migration bug (empty bodies, missing columns,
    wrong FK order) blows up the suite instead of passing silently.
    """
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(eng, "connect")
    def _set_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    with eng.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")

    yield eng
    eng.dispose()


@pytest.fixture(name="session")
def fixture_session(engine):
    """Per-test session with SAVEPOINT-based rollback for isolation.

    The outer transaction is held open for the duration of the test; the
    Session joins it via a SAVEPOINT, so any `session.commit()` in app code
    releases the savepoint instead of committing the outer tx. On teardown
    we roll the outer tx back, wiping anything the test wrote.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(name="client")
def fixture_client(session):
    """TestClient wired to the test session via dependency override."""

    def _override_get_db():
        yield session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Event bus reset
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_event_bus():
    """Clear event bus subscriptions before each test."""
    bus.reset()
    yield
    bus.reset()


# ---------------------------------------------------------------------------
# Sample data fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(name="sample_account")
def fixture_sample_account(session):
    """A pre-created account."""
    from backend.accounts.service import create_account

    return create_account(
        session,
        email="alice@example.com",
        patient_name="Alice",
        patient_age=72,
        patient_diagnosis_stage="mild",
        patient_notes="test account",
    )


@pytest.fixture(name="sample_anchor_public")
def fixture_sample_anchor_public(session):
    """A public anchor (no owner)."""
    from backend.devices.service import create_anchor

    return create_anchor(session, label="Lobby Anchor", visibility="public")


@pytest.fixture(name="sample_anchor_private")
def fixture_sample_anchor_private(session, sample_account):
    """A private anchor owned by sample_account."""
    from backend.devices.service import create_anchor

    return create_anchor(
        session,
        label="Private Anchor",
        visibility="private",
        owner_account_id=sample_account.id,
    )


@pytest.fixture(name="sample_tag")
def fixture_sample_tag(session, sample_account):
    """A tag belonging to sample_account."""
    from backend.devices.service import create_tag

    return create_tag(session, sample_account.id, label="Alice Tag")
