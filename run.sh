#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
python -c "import en_core_web_sm" 2>/dev/null || python -m spacy download en_core_web_sm
mkdir -p data
PORT="${1:-8501}"
streamlit run app.py --server.port "$PORT"
