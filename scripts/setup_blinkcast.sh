#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
  echo "[setup] Created .env from .env.example (please fill in real secrets/API keys)"
fi

read_env_var() {
  local key="$1"
  local default_val="$2"
  if [ -f .env ]; then
    local val
    val="$(grep -E "^${key}=" .env | tail -n 1 | cut -d '=' -f2- | tr -d '\r' | sed -E 's/^["'\'']|["'\'']$//g' || true)"
    if [ -n "$val" ]; then
      echo "$val"
      return
    fi
  fi
  echo "$default_val"
}

DB_NAME="$(read_env_var POSTGRES_DB readaria)"
DB_USER="$(read_env_var POSTGRES_USER postgres)"

echo "[setup] Starting PostgreSQL & Redis via Docker Compose..."
docker compose up -d postgres redis

echo "[setup] Waiting for PostgreSQL to become ready..."
for _ in $(seq 1 30); do
  if docker compose exec -T postgres pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

BASE_EXISTS="$(docker compose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -tAc "SELECT to_regclass('public.global_articles');" | tr -d '[:space:]')"
if [ -z "$BASE_EXISTS" ] || [ "$BASE_EXISTS" = "NULL" ]; then
  echo "[setup] Initializing base schema from backend/storage/schemas.sql..."
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" \
    < backend/storage/schemas.sql
else
  echo "[setup] Base schema already exists (global_articles found)."
fi

echo "[setup] Seeding initial source_types from backend/storage/init_data.sql..."
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" \
  < backend/storage/init_data.sql

echo "[setup] Applying migration 2026_11_30_blinkcast_learning_features.sql..."
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" \
  < backend/storage/migrations/2026_11_30_blinkcast_learning_features.sql

echo "[setup] Done! Start backend with: uvicorn backend.api.main:app --reload"
echo "[setup] Then trigger initial curated fetch: POST /api/v1/curated/refresh"
