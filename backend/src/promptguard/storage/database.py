"""Shared SQLite/PostgreSQL engine and transactional schema initialization."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Connection, Engine, create_engine, event, make_url
from sqlalchemy.pool import StaticPool


def database_engine(database_url: str | None = None) -> Engine:
    raw = os.getenv("DATABASE_URL") if database_url is None else database_url
    if raw is None:
        directory = Path.home() / ".promptguard"
        directory.mkdir(exist_ok=True)
        url = URL.create("sqlite", database=str(directory / "promptguard.db"))
    else:
        url = make_url(raw)

    if url.drivername in {"postgresql", "postgresql+psycopg"}:
        return create_engine(url.set(drivername="postgresql+psycopg"), hide_parameters=True)
    if url.drivername != "sqlite":
        raise ValueError("Expected a SQLite or PostgreSQL database URL")

    engine = create_engine(
        url,
        hide_parameters=True,
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=StaticPool if url.database in (None, "", ":memory:") else None,
    )

    @event.listens_for(engine, "connect")
    def foreign_keys(connection: sqlite3.Connection, _: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


@contextmanager
def startup_transaction(engine: Engine) -> Iterator[Connection]:
    """Serialize migrations and first-use seeding across concurrent workers."""
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(710985334)")
        yield connection


def migrate(connection: Connection) -> None:
    package = Path(__file__).resolve().parents[1]
    location = package / "migrations"
    if not location.is_dir():
        location = package.parents[1] / "migrations"
    config = Config()
    config.set_main_option("script_location", str(location).replace("%", "%%"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
