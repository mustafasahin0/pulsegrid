"""Alembic environment — async engine, metadata from app models."""
import asyncio
from logging.config import fileConfig

from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.config import settings
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def engine_options() -> dict[str, str]:
    """The ``[alembic]`` section with the live ``DATABASE_URL`` overlaid.

    The URL must not be stored through
    ``config.set_main_option("sqlalchemy.url", ...)``: that value is handed to
    ``configparser.ConfigParser.set``, whose ``BasicInterpolation.before_set``
    raises on any raw ``%`` that is not part of a ``%(name)s`` reference
    (alembic's own docstring for ``set_main_option`` documents the escaping
    requirement). A ``DATABASE_URL`` with percent-encoded credentials — ``%40``
    for ``@``, ``%23`` for ``#``, ``%3A`` for ``:`` — is standard practice when
    the password contains one of those characters, and storing it that way made
    every alembic command die with ``ValueError: invalid interpolation syntax``
    at import time, before a connection was even attempted.

    Overlaying the key in the dict passed to the engine factory keeps the URL
    byte-for-byte intact. The section is merged rather than replaced so that
    any ``sqlalchemy.*`` pool or ``echo`` option added to ``alembic.ini`` later
    still applies.

    The offline path is deliberately left alone: it passes
    ``settings.database_url`` straight to ``context.configure(url=...)``, and
    escaping the URL there would put a literal ``%%`` into the emitted SQL.
    """
    options = dict(config.get_section(config.config_ini_section, {}))
    options["sqlalchemy.url"] = settings.database_url
    return options


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL, no DB connection)."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        engine_options(),
        prefix="sqlalchemy.",
        poolclass=None,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
