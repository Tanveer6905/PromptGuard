import json
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from promptguard.storage import models, repository
from promptguard.storage.database import database_engine
from promptguard.storage.replay import initialize, replay


def test_schema_and_atomic_rollback(database_url: str) -> None:
    engine = database_engine(database_url)
    try:
        initialize(engine)
        with engine.connect() as conn:
            assert not compare_metadata(MigrationContext.configure(conn), models.Base.metadata)
            if conn.dialect.name == "sqlite":
                assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        report = replay("support")
        # Trigger a database failure after the snapshot, baseline and its evidence have flushed.
        report.candidate.run_id = report.baseline.run_id
        with pytest.raises(IntegrityError), Session(engine) as session, session.begin():
            repository.save(session, report)
        with Session(engine) as session:
            for model, total in [(models.Suite, 3), (models.Run, 6), (models.CaseResult, 22)]:
                assert session.scalar(select(func.count()).select_from(model)) == total
            assert session.get(models.Suite, str(report.suite_id)) is None
            for row in session.scalars(select(models.CaseResult)):
                text = json.dumps(row.attempts)
                assert not any(
                    token in text
                    for token in ("pg_test_", "alex@", "02139", "A19", "secure profile")
                )
    finally:
        engine.dispose()


def test_default_local_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    engine = database_engine()
    try:
        initialize(engine)
        assert (tmp_path / ".promptguard" / "promptguard.db").is_file()
    finally:
        engine.dispose()
