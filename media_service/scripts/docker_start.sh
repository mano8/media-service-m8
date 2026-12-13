#!/bin/sh
set -e

# Refuse the debugger in production (media-documents plan T36c). With
# VSCODE_DEBUG=true the server starts under debugpy on 0.0.0.0:5678 with no
# authentication: anyone who reaches the port runs code in the service. The
# check runs first, before migrations, and mirrors the settings' is_production
# (ENVIRONMENT=production or a true STRICT_PRODUCTION_MODE, read as pydantic
# reads a bool). Settings refuse it too, for values that come from a .env file.
strict_mode=$(printf '%s' "${STRICT_PRODUCTION_MODE:-}" | tr '[:upper:]' '[:lower:]')
case "$strict_mode" in
  1|true|t|yes|y|on) strict_mode=true ;;
  *) strict_mode=false ;;
esac
if [ "${VSCODE_DEBUG:-}" = "true" ] && { [ "${ENVIRONMENT:-}" = "production" ] || [ "$strict_mode" = "true" ]; }; then
  echo "ERROR: DEBUGPY_REFUSED_IN_PRODUCTION: VSCODE_DEBUG=true is refused when" \
    "ENVIRONMENT=production or STRICT_PRODUCTION_MODE is set; debugpy would" \
    "listen on 0.0.0.0:5678 with no authentication. Unset VSCODE_DEBUG." >&2
  exit 78
fi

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
