FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8501

WORKDIR /app

# Install minimal system dependencies for C++ extensions (chroma-hnswlib), OCR & healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for optimal Docker layer caching
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    python -m spacy download en_core_web_sm

# Copy application source & configuration (excluding data/ via .dockerignore)
COPY .streamlit ./.streamlit
COPY src ./src
COPY app.py config.py seed_hospitals.py docker-entrypoint.sh ./

RUN chmod +x /app/docker-entrypoint.sh && mkdir -p /app/data

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
  CMD curl --fail http://localhost:${PORT}/_stcore/health || exit 1

ENTRYPOINT ["./docker-entrypoint.sh"]
