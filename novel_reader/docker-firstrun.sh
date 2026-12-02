#!/usr/bin/env sh
# Inkwell first-run stack: adds its own Postgres so a fresh clone needs only Docker.
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "[ERROR] .env not found. Run: cp .env.example .env  (then fill SECRET_KEY / admin)"
  exit 1
fi

FRONTEND_PORT="$(sed -n 's/^FRONTEND_PORT=//p' .env | tr -d '\r' | tail -n1)"
: "${FRONTEND_PORT:=5300}"

echo "Starting the first-run stack (builds images on first run, may take a few minutes)..."
docker compose -f docker-compose.yml -f docker-compose.firstrun.yml up -d --build

echo
echo "First-run stack is up."
echo "  App:      http://localhost:${FRONTEND_PORT}"
echo "  Postgres: 127.0.0.1:5433 (user/password/db from .env POSTGRES_*)"
echo "First start scans the content and builds the database: expect 1-3 minutes."
echo "Stop with:  docker compose -f docker-compose.yml -f docker-compose.firstrun.yml down -v"
echo "              (the -v also deletes the container database)"