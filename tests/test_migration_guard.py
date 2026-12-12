"""``media_service.core.migration_guard`` on its own (T36b).

``tests/test_migrations.py`` drives it through Alembic; these cases pin each
branch and the operator message directly.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

from media_service.core.migration_guard import (
    RUNBOOK,
    UnknownRevisionError,
    recorded_revisions,
    refuse_unknown_revisions,
)

TABLE = "alembic_version_media"
SHIPPED = {"0001_pkg_baseline", "806a45aab65f"}


@pytest.fixture
def engine(tmp_path: Path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'guard.db'}")
    yield engine
    engine.dispose()


def _record(engine, *revisions: str) -> None:
    with engine.begin() as conn:
        conn.execute(sa.text(f"CREATE TABLE {TABLE} (version_num VARCHAR(32))"))
        for revision in revisions:
            conn.execute(sa.text(f"INSERT INTO {TABLE} VALUES (:r)"), {"r": revision})


def test_a_database_without_the_version_table_records_nothing(engine):
    with engine.connect() as conn:
        assert recorded_revisions(conn, TABLE) == set()
        refuse_unknown_revisions(conn, TABLE, SHIPPED)


def test_an_empty_version_table_passes(engine):
    _record(engine)
    with engine.connect() as conn:
        refuse_unknown_revisions(conn, TABLE, SHIPPED)


def test_shipped_revisions_pass(engine):
    _record(engine, "806a45aab65f", "0001_pkg_baseline")
    with engine.connect() as conn:
        assert recorded_revisions(conn, TABLE) == SHIPPED
        refuse_unknown_revisions(conn, TABLE, SHIPPED)


def test_an_unknown_revision_is_refused_with_an_actionable_message(engine):
    _record(engine, "0001_pkg_baseline", "zz_unknown", "aa_unknown")
    with engine.connect() as conn, pytest.raises(UnknownRevisionError) as refused:
        refuse_unknown_revisions(conn, TABLE, SHIPPED)
    message = str(refused.value)
    assert message.startswith(f"{TABLE} names revision(s) aa_unknown, zz_unknown,")
    assert "0001_pkg_baseline" not in message.split("which")[0]
    assert "Do not copy a revision file into the container" in message
    assert RUNBOOK in message
    assert RUNBOOK.endswith("DATA_MIGRATION_RUNBOOK.md §10")


def test_the_refusal_is_a_runtime_error():
    assert issubclass(UnknownRevisionError, RuntimeError)
