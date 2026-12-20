"""Alembic runtime configuration.

All ORM models live in ``app.models.entities`` so autogenerate and the
migrations always compare against the complete metadata, including the AI
cache table.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.models.entities import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Return the migration URL, preferring the environment for credentials.

    ``DATABASE_URL`` is the same variable used by the API and seed scripts, so
    production credentials stay in the environment rather than in alembic.ini.
    Programmatic callers (tests or deployment tools) may still set the URL on
    the Alembic Config when no environment override is present.
    """

    configured = config.get_main_option("sqlalchemy.url") or ""
    url = os.environ.get("DATABASE_URL") or configured
    if not url:
        raise RuntimeError("DATABASE_URL is required to run Alembic migrations")
    return url


def run_migrations_offline() -> None:
    """Emit SQL to stdout without creating an Engine."""

    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply migrations through a live database connection."""

    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_database_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            # SQLite cannot ALTER constraints in place; later revisions can use
            # batch mode on it while MySQL keeps regular ALTER/DROP statements.
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
