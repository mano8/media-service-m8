#!/bin/sh
set -e

# Migrations (D-09 / R-05, T36): the image ships its own hand-written chain
# under /opt/media_service/alembic/versions and pre_start.sh applies it. Nothing
# is generated here any more.
#
# The legacy directory below is kept for stacks that still hold a pre-T36
# revision: a database whose alembic_version_media names that root needs the
# file to resolve. A stack that only has the older m8_app copy gets it copied
# into place once, as before. Nothing is generated into either directory.
MIGRATION_DIR=/opt/shared_migrations/media/versions
LEGACY_MIGRATION_DIR=/opt/shared_migrations/m8_app/versions
# Alembic skips a version location that does not exist, so the directory is
# created only when there is a legacy file to move into it.
if [ -d "$LEGACY_MIGRATION_DIR" ] && [ -z "$(find "$MIGRATION_DIR" -maxdepth 1 -name '*.py' -print -quit 2>/dev/null)" ]; then
    mkdir -p "$MIGRATION_DIR"
    for revision in "$LEGACY_MIGRATION_DIR"/*.py; do
        [ -f "$revision" ] || continue
        if grep -q "media_service" "$revision"; then
            cp "$revision" "$MIGRATION_DIR/"
        fi
    done
fi

# Run any pre-start tasks
echo "Initialyse DB and data..."
echo "Checking if pre_start.sh exists at $(pwd)/media_service/scripts/pre_start.sh"
ls -l $(pwd)/media_service/scripts/pre_start.sh
if ! ./media_service/scripts/pre_start.sh; then
    echo "Failed to initialise DB and data"
    exit 1  # Ensure the script exits if needed
fi

# Start the FastAPI server
if [ "$VSCODE_DEBUG" = "true" ]; then
  echo "Starting media_service under VS Code debugpy..."
  exec python -m debugpy \
    --listen 0.0.0.0:5678 \
    --wait-for-client \
    -m uvicorn media_service.main:app \
      --host 0.0.0.0 --port 8000 --reload
else
  exec uvicorn media_service.main:app --host 0.0.0.0 --port 8000
fi
