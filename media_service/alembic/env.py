"""
Alembic environment configuration module.

Handles database migrations in offline and online modes. Production applies
only the packaged, hand-written chain under ``alembic/versions`` (branch
``pkg``, D-09 / R-05); nothing autogenerates at boot. ``target_metadata`` stays
here for a developer's ``alembic check`` / ``revision --autogenerate``, whose
output is a draft to hand-write from, never a revision to ship as is.
"""
# pylint: disable=invalid-name,too-many-arguments,too-few-public-methods
# pylint: disable=unused-import,consider-using-f-string,no-member
# pylint: disable=redefined-builtin,unused-argument

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from typing import Any, Literal

from alembic import context
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, engine_from_config, pool
from sqlmodel import SQLModel

from media_service.core.config import settings
from media_service.core.migration_guard import refuse_unknown_revisions
from media_service.core.utc_session import pin_utc_session
import media_service.db_models  # noqa: F401

# ---------------------------------------------------------------------
# PYTHONPATH (Docker / monorepo safe)
# ---------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# ---------------------------------------------------------------------
# ALEMBIC CONFIG
# ---------------------------------------------------------------------
config = context.config

if config.config_file_name:
    # Keep loggers configured before Alembic was invoked: the default (True)
    # silences them, which matters when Alembic runs in-process (the tests).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = SQLModel.metadata

VERSION_TABLE = config.get_main_option("version_table")


# ---------------------------------------------------------------------
# DATABASE URL
# ---------------------------------------------------------------------
def get_url() -> str:
    """Return database URL from settings."""
    return str(settings.SQLALCHEMY_DATABASE_URI)


# ---------------------------------------------------------------------
# INCLUDE OBJECT FILTER
# ---------------------------------------------------------------------
def include_object(
    object: Any,  # noqa: A002
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: Any,
) -> bool:
    """
    Filter database objects included in migrations.
    """
    if type_ == "table":
        if name == VERSION_TABLE:
            return True
        return not reflected

    return True


# ---------------------------------------------------------------------
# RENDER ITEM — emit imports for media_service custom column types
# ---------------------------------------------------------------------
def render_item(type_: str, obj: Any, autogen_context: Any) -> Literal[False]:
    """Ensure custom column types emit their import in generated migrations.

    Alembic renders a user-defined type as ``module.Class(...)`` but does not
    add the matching ``import module`` line, which raises ``NameError`` at
    migration time (e.g. ``media_service.core.db_models.UUIDString``). Register
    the import for any media_service type, then fall back to default rendering.
    """
    if type_ == "type":
        module = obj.__class__.__module__
        if module.startswith("media_service"):
            autogen_context.imports.add(f"import {module}")
    return False


# ---------------------------------------------------------------------
# OFFLINE MIGRATIONS
# ---------------------------------------------------------------------
def run_migrations_offline() -> None:
    """Run migrations in offline mode."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        include_object=include_object,
        render_item=render_item,
        version_table=VERSION_TABLE,
    )

    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------
# ONLINE MIGRATIONS
# ---------------------------------------------------------------------
def refuse_mysql_server(connection: Connection) -> None:
    """Refuse a MySQL server: the media schema does not fit its key limit.

    ``SELECTED_DB`` is only a declaration, and MySQL and MariaDB share the
    ``mysql+pymysql`` driver; this checks the server actually connected. MySQL
    8.4 rejects the media tables (``UNIQUE (storage_bucket, object_key)`` is
    4348 bytes in ``utf8mb4``, over InnoDB's 3072); MariaDB accepts them (T36).
    """
    dialect = connection.dialect
    if dialect.name == "mysql" and not getattr(dialect, "is_mariadb", False):
        raise RuntimeError(
            "media-service does not support MySQL (its unique keys exceed the "
            "3072-byte index limit); use PostgreSQL or MariaDB"
        )


def _shipped_revisions() -> set[str]:
    """Every revision id the configured version locations hold."""
    script = ScriptDirectory.from_config(config)
    return {rev.revision for rev in script.walk_revisions()}


def _run_with(connection: Connection) -> None:
    """Configure the context on *connection* and run the migrations.

    A recorded revision the image does not ship is refused first (T36b): the
    image's version locations are its only ones, so such a row was written by
    something this image cannot vouch for.
    """
    refuse_mysql_server(connection)
    if VERSION_TABLE:
        refuse_unknown_revisions(connection, VERSION_TABLE, _shipped_revisions())
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_object=include_object,
        render_item=render_item,
        version_table=VERSION_TABLE,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in online mode.

    A caller may hand in its own connection as ``config.attributes
    ["connection"]`` (the migration tests do); otherwise one is opened on the
    service's database URL.
    """
    supplied = config.attributes.get("connection")
    if supplied is not None:
        _run_with(supplied)
        return

    configuration: dict[str, Any] = dict(
        config.get_section(config.config_ini_section) or {}
    )
    configuration["sqlalchemy.url"] = get_url()

    # A UTC session makes the timestamp -> timestamptz ALTER of
    # 0001_pkg_baseline read existing naive rows as UTC (G23).
    connectable = pin_utc_session(
        engine_from_config(
            configuration,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
    )

    with connectable.connect() as connection:
        _run_with(connection)


# ---------------------------------------------------------------------
# ENTRYPOINT
# ---------------------------------------------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
