#!/bin/sh
set -e
set -x

# Ensure PYTHONPATH is set correctly
export PYTHONPATH=/opt:/opt/media_service

echo "Current working directory: $(pwd)"

echo "Initialysing DB..."
python -m media_service.fastapi_pre_start || { echo "Failed to initialise DB"; exit 1; }

# Run migrations: the packaged chain only (D-09 / R-05, T36; T36b).
# `pkg@head` applies the hand-written revisions shipped in the image. Every
# version location is inside the image: the `pkg` chain and one no-op stub per
# measured legacy head, so the row a pre-T36 boot left in alembic_version_media
# still resolves. What holds: a legacy root's upgrade() is never called, but
# Alembic imports every .py file of every version location to build its map;
# that is why no location may be a directory another container can write.
# A database whose recorded revision is neither a stub nor a `pkg` revision is
# refused before any DDL (media_service.core.migration_guard), with the
# runbook's next step (DATA_MIGRATION_RUNBOOK.md §10). `upgrade heads` is never
# run: Alembic does not order independent roots.
echo "Run Migrations"
alembic -c /opt/media_service/alembic.ini upgrade pkg@head || { echo "Migration failed (an unknown recorded revision is refused: see DATA_MIGRATION_RUNBOOK.md section 10)"; exit 1; }

# Create initial data in DB
# echo "Create initial data in DB"
# python -m media_service.initial_data || { echo "Failed to create initial data"; exit 1; }
