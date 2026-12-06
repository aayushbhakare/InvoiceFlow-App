#!/bin/bash
set -e

echo "=== Collecting static files ==="
python manage.py collectstatic --noinput

echo "=== Running database migrations ==="
python manage.py migrate --noinput
echo "=== Migrations completed successfully ==="

# Start Celery worker & beat only when REDIS_URL is configured
if [ -n "$REDIS_URL" ] && [ "${ENABLE_CELERY:-true}" = "true" ]; then
    echo "=== Starting Celery worker & beat ==="
    celery -A backend worker -l info --concurrency=1 --max-tasks-per-child=50 &
    celery -A backend beat -l info &
else
    echo "=== Skipping Celery (REDIS_URL not set or ENABLE_CELERY=false) ==="
fi

echo "=== Starting Gunicorn ==="
exec gunicorn backend.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 2 --timeout 120
