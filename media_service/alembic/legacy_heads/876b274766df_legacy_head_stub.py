"""Stub of the legacy head ``876b274766df`` (T36b).

Measured origin: ``fa-ui-m8`` ``hardened_ui_m8``, the copied ``m8_app`` revision (4 tables). A pre-T36 boot recorded this id in
``alembic_version_media``; the file that created the schema lived in the
stack's writable ``shared_migrations`` mount, which the image no longer reads.
This stub carries the same revision id so that ``upgrade pkg@head`` resolves
the database's row from the image alone. ``0001_pkg_baseline`` does the
schema work; the original file is kept byte for byte, for the tests only, in
``tests/fixtures/legacy_migrations/``.

Revision ID: 876b274766df
Revises:
Create Date: 2026-12-12
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "876b274766df"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Do nothing: the schema is ``0001_pkg_baseline``'s concern."""


def downgrade() -> None:
    """Do nothing: there is nothing this stub created."""
