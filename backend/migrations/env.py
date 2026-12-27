"""Run migrations on the same connection as the startup transaction."""

from alembic import context
from sqlalchemy import Connection

from promptguard.storage.database import database_engine, startup_transaction
from promptguard.storage.models import Base


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if "connection" in context.config.attributes:
    run(context.config.attributes["connection"])
else:
    engine = database_engine()
    try:
        with startup_transaction(engine) as connection:
            run(connection)
    finally:
        engine.dispose()
