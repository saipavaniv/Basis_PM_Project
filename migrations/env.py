"""Alembic environment: the schema is basis.db.metadata; the URL is the same one the app uses."""
from alembic import context
from sqlalchemy import create_engine

from basis.config import get_settings
from basis.db import metadata

target_metadata = metadata
url = get_settings().database_url


def run_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=url.startswith("sqlite"))
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
