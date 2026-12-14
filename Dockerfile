FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl libatomic1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --upgrade pip && pip install -r requirements.txt \
    && python -m playwright install --with-deps chromium

COPY src ./src
COPY data ./data
RUN mkdir -p /data /output

ENV PYTHONPATH=/app/src
ENTRYPOINT ["python", "-m", "job_agent"]
