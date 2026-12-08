#!/usr/bin/env bash
set -e

mkdir -p /app/data/hospitals /app/data/public

# Auto-seed initial hospital nodes only if the mounted data volume has no hospital DBs yet
if [ -z "$(find /app/data/hospitals -name '*.db' -print -quit 2>/dev/null)" ]; then
  echo "[SAMHITA-AI] Empty hospital data volume detected — seeding baseline hospital nodes..."
  python seed_hospitals.py
fi

PORT="${PORT:-8501}"
exec streamlit run app.py \
  --server.port="$PORT" \
  --server.address=0.0.0.0 \
  --server.headless=true
