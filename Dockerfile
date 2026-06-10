# Tierra Clara — imagen para Cloud Run.
# Python (API + agentes ADK) + Node (MongoDB MCP Server vía npx).
FROM python:3.11-slim

# Node 20 + MongoDB MCP Server pre-instalado (evita descarga en runtime)
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
 && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && npm install -g mongodb-mcp-server@1.12.0 \
 && apt-get purge -y curl gnupg && apt-get autoremove -y \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instala el paquete (el build de hatchling necesita pyproject + src/)
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e .

# Código de runtime
COPY app ./app
COPY frontend ./frontend

# Vertex AI vía la service account de Cloud Run (ADC). No se incluye JSON de credenciales.
ENV GOOGLE_GENAI_USE_VERTEXAI=TRUE \
    PYTHONUNBUFFERED=1

# Cloud Run inyecta $PORT (8080 por defecto)
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
