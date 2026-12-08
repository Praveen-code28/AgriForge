#!/bin/sh
# Run Alembic migrations before starting the API. The loop tolerates a
# database that is still accepting connections during container startup; the
# Compose healthcheck usually means the DB is already ready by the time we get
# here, but this keeps direct `docker run` usage reliable too.
set -eu

MAX_ATTEMPTS="${DB_MIGRATION_MAX_ATTEMPTS:-10}"
SLEEP_SECONDS="${DB_MIGRATION_RETRY_SECONDS:-3}"
attempt=1

echo "[entrypoint] applying database migrations (alembic upgrade head)"
until alembic upgrade head; do
    if [ "$attempt" -ge "$MAX_ATTEMPTS" ]; then
        echo "[entrypoint] database migrations failed after ${attempt} attempts" >&2
        exit 1
    fi
    attempt=$((attempt + 1))
    echo "[entrypoint] migration attempt failed; retrying in ${SLEEP_SECONDS}s (${attempt}/${MAX_ATTEMPTS})"
    sleep "$SLEEP_SECONDS"
done

echo "[entrypoint] migrations complete; starting: $*"
exec "$@"
