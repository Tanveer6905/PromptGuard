import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from promptguard.api import create_app
from promptguard.storage.database import database_engine


@pytest.fixture
def database_url(tmp_path: Path) -> Iterator[str]:
    """Use an isolated file or a private test schema, never the user's DATABASE_URL."""
    postgres = os.getenv("PROMPTGUARD_TEST_POSTGRES")
    if not postgres:
        yield f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
        return

    schema = "pgtest_" + uuid4().hex
    engine = database_engine(postgres)
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        url = make_url(postgres).update_query_dict({"options": f"-csearch_path={schema}"})
        yield url.render_as_string(hide_password=False)
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def client(database_url: str) -> Iterator[TestClient]:
    with TestClient(create_app(database_url)) as client:
        yield client
