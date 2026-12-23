#!/usr/bin/env bash
set -e

echo "Starting Ollama server..."
ollama serve &
for i in $(seq 1 30); do
  if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "Ensuring llama3.2:1b model is available..."
ollama pull llama3.2:1b || true

echo "Running DB migrations & seed..."
alembic upgrade head
python -m app.seed

echo "Starting FastAPI on port ${PORT:-7860}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
