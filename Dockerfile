FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config ./config
COPY db ./db
COPY api ./api
COPY agent ./agent
COPY generation ./generation
COPY retrieval ./retrieval
COPY security ./security
COPY caching ./caching
COPY observability ./observability
COPY ingestion ./ingestion
COPY data ./data
COPY alembic ./alembic
COPY alembic.ini .
COPY main.py .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
