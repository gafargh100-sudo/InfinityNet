FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INFINITYNET_BIND=0.0.0.0 \
    INFINITYNET_PORT=8080 \
    INFINITYNET_DB=/data/infinitynet.sqlite3

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY backend /app/backend
COPY dashboard /app/dashboard

RUN addgroup --system --gid 10001 infinitynet \
    && adduser --system --uid 10001 --ingroup infinitynet infinitynet \
    && mkdir -p /data \
    && chown -R infinitynet:infinitynet /data /app
USER 10001:10001

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "--timeout", "30", "--access-logfile", "-", "--error-logfile", "-", "backend.wsgi:app"]
