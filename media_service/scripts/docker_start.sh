#!/bin/sh
set -e

# Migrations (D-09 / R-05, T36; T36b): the image ships its own hand-written
# chain and a stub for each measured legacy head, under /opt/media_service/
# alembic, and pre_start.sh applies it. Nothing is generated, copied or read
# from a shared directory: the stacks no longer mount /opt/shared_migrations.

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
