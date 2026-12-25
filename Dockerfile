FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LABELPRINT_CONFIG_PATH=/data/config.json

WORKDIR /app

# cups-client provides `lp` and `lpstat` for optional USB/CUPS printing; git enables 1-click updates
RUN apt-get update \
    && apt-get install -y --no-install-recommends cups-client git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY VERSION .
COPY app ./app
COPY static ./static
COPY templates ./templates

RUN mkdir -p /data /tmp/labelprint_jobs

EXPOSE 8085

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8085/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8085", "--proxy-headers", "--forwarded-allow-ips", "*"]
