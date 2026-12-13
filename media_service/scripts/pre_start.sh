#!/bin/sh
set -e
set -x

# Ensure PYTHONPATH is set correctly
export PYTHONPATH=/opt:/opt/media_service

echo "Current working directory: $(pwd)"

echo "Initialysing DB..."
python -m media_service.fastapi_pre_start || { echo "Failed to initialise DB"; exit 1; }

# Run migrations: the packaged chain only (D-09 / R-05, T36).
# `pkg@head` applies the hand-written revisions shipped in the image. A legacy
# root in /opt/shared_migrations/media/versions is there so the row a pre-T36
# boot left in alembic_version_media still names a known revision; its
# upgrade() is never called. Alembic still imports that file, like every .py
# file of every version location, at every start, so whatever can write to the
# shared directory can run code here. (`upgrade heads` would also run that
# legacy root on an empty database, and Alembic does not order two
# independent roots.)
echo "Run Migrations"
alembic -c /opt/media_service/alembic.ini upgrade pkg@head || { echo "Migration failed"; exit 1; }

# Create initial data in DB
# echo "Create initial data in DB"
# python -m media_service.initial_data || { echo "Failed to create initial data"; exit 1; }
