FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OLLAMA_URL=http://127.0.0.1:11434 \
    OLLAMA_MODEL=llama3.2:1b \
    OLLAMA_MODELS=/tmp/ollama_models \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates zstd libreoffice-writer libreoffice-calc libreoffice-impress \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN sed -i 's/\r$//' start_hf.sh && chmod +x start_hf.sh && mkdir -p /tmp/ollama_models /app/workspace

EXPOSE 7860
CMD ["./start_hf.sh"]
