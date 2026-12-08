#!/usr/bin/env bash
set -e

mkdir -p /app/data/hospitals /app/data/public

# Initialize /app/data from baked-in full dataset (350+ cases/hospital) if empty
if [ -z "$(find /app/data/hospitals -name '*.db' -print -quit 2>/dev/null)" ]; then
  if [ -d /app/seed_data/hospitals ]; then
    echo "[SAMHITA-AI] Initializing pre-seeded 350+ records per hospital into /app/data..."
    cp -a /app/seed_data/. /app/data/
  else
    echo "[SAMHITA-AI] Empty hospital data volume detected — seeding baseline hospital nodes..."
    python seed_hospitals.py
  fi
fi

# If SEED_NODE_CODE is set at runtime (e.g. Railway Variables), configure hospital login code
if [ -n "${SEED_NODE_CODE:-}" ]; then
  python - <<'PY'
import os
import config
from src.node.auth import set_code, has_code

target = os.environ["SEED_NODE_CODE"].strip()
cred_file = config.DATA_DIR / ".seed_credentials.txt"
old_creds = {}
if cred_file.exists():
    for line in cred_file.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            hosp, code = line.split(":", 1)
            old_creds[hosp.strip()] = code.strip()

if len(target) >= config.LOGIN_MIN_LEN:
    updated = {}
    for hosp in config.HOSPITALS:
        if not has_code(hosp):
            set_code(hosp, target)
            updated[hosp] = target
        elif hosp in old_creds and old_creds[hosp] != target:
            if set_code(hosp, target, current_code=old_creds[hosp]):
                updated[hosp] = target
    if updated:
        cred_file.write_text(
            "".join(f"{h}: {c}\n" for h, c in updated.items()),
            encoding="utf-8",
        )
        print(f"[SAMHITA-AI] Configured SEED_NODE_CODE login for {len(updated)} hospital(s).")
else:
    print(f"[SAMHITA-AI] SEED_NODE_CODE ignored (must be at least {config.LOGIN_MIN_LEN} characters).")
PY
fi

PORT="${PORT:-8501}"
exec streamlit run app.py \
  --server.port="$PORT" \
  --server.address=0.0.0.0 \
  --server.headless=true
