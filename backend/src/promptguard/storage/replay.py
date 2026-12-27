"""Offline first-use fixtures and explicit replay writes."""

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from .. import service
from ..contracts import DiffReport
from ..ingest import PRESETS, load_recording, load_suite, preset
from .database import database_engine, migrate, startup_transaction
from .models import Suite
from .repository import save


def replay(slug: str, *, control: bool = False) -> DiffReport:
    root = preset(slug)
    suite = load_suite(root / "suite.yaml")
    before = load_recording(root / "v1.json", "baseline")
    after = before if control else load_recording(root / "v2.json", "candidate")
    return service.gate(suite, before, after)


def initialize(engine: Engine) -> None:
    with startup_transaction(engine) as connection:
        migrate(connection)
        with Session(connection) as session, session.begin():
            for slug in PRESETS:
                # Only startup owns this ID. User-requested replays always get a fresh UUID.
                seed_id = uuid5(NAMESPACE_URL, f"promptguard:seed:{slug}:1")
                if session.get(Suite, str(seed_id)) is None:
                    report = replay(slug)
                    save(session, report.model_copy(update={"suite_id": seed_id}))


def persist_gate(report: DiffReport) -> None:
    """Persist a completed CLI comparison without starting the HTTP application."""
    engine = database_engine()
    try:
        with startup_transaction(engine) as connection:
            migrate(connection)
            with Session(connection) as session, session.begin():
                save(session, report)
    finally:
        engine.dispose()
