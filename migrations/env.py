"""Alembic migration runner.

Migrations are versioned scripts that move the schema forward one step at a time, so the
laptop database, the test database and RDS can all be brought to exactly the same shape
with one command:  uv run alembic upgrade head
"""
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from railhop.db.tables import Base

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _url() -> str:
    # tests pass the URL in directly; everything else uses the environment variable
    url = config.attributes.get("url") or config.get_main_option("sqlalchemy.url") or os.environ.get("RAILHOP_DATABASE_URL")
    if not url:
        raise SystemExit("Set RAILHOP_DATABASE_URL, e.g. postgresql+psycopg://railhop:railhop@localhost:5432/railhop")
    return url


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (alembic upgrade head --sql)."""
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with create_engine(_url()).connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
