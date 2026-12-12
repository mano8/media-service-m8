"""Refuse a database whose recorded revision this image does not ship (T36b).

The image carries every revision it can resolve: the packaged chain (branch
``pkg``) and one no-op stub per measured legacy head. Since nothing is read
from a ``shared_migrations`` mount any more, a database whose
``alembic_version_media`` names any other revision was migrated by something
this image does not know: an unmeasured legacy autogenerate, or a newer image.
Upgrading it would guess, so the start is refused with a message that tells
the operator what to do, before Alembic's own ``Can't locate revision``.
"""

from __future__ import annotations

from collections.abc import Iterable

import sqlalchemy as sa
from sqlalchemy import Connection

#: Where the operator finds the procedure the message points to.
RUNBOOK = "docker_compose/hardened_media_m8/DATA_MIGRATION_RUNBOOK.md §10"


class UnknownRevisionError(RuntimeError):
    """The database names a revision this image does not ship."""


def recorded_revisions(connection: Connection, version_table: str) -> set[str]:
    """Return the revisions *version_table* records (none if it is absent)."""
    if not sa.inspect(connection).has_table(version_table):
        return set()
    version_num = sa.column("version_num", sa.String)
    query = sa.select(version_num).select_from(sa.table(version_table))
    return set(connection.execute(query).scalars())


def refuse_unknown_revisions(
    connection: Connection, version_table: str, shipped: Iterable[str]
) -> None:
    """Raise :class:`UnknownRevisionError` if a recorded revision is not shipped.

    *shipped* is every revision id the image's version locations hold.
    """
    unknown = sorted(recorded_revisions(connection, version_table) - set(shipped))
    if unknown:
        raise UnknownRevisionError(
            f"{version_table} names revision(s) {', '.join(unknown)}, which this "
            "image does not ship (neither a packaged `pkg` revision nor a stub of "
            "a measured legacy head). Refusing to migrate. Do not copy a revision "
            "file into the container. Restore the database from its backup, or "
            "dump its schema and have a measured, guarded step added to the "
            f"packaged chain; see {RUNBOOK}."
        )
