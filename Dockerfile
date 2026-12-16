FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# ca-certificates for HTTPS calls made by monitor scripts, tzdata for cron schedules.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir tzdata

COPY zhigeng ./zhigeng
COPY web ./web
COPY templates ./templates

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=3)"

CMD ["python", "-m", "zhigeng", "--host", "0.0.0.0", "--port", "8765", "--data-dir", "/data"]
