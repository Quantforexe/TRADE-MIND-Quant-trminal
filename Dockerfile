# TradeMind — Made by HAIL: container image for self-hosted (private LAN) deployments.
# Render uses the native Python runtime via render.yaml instead.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY hail ./hail
RUN pip install --no-cache-dir . && pip install --no-cache-dir "psycopg[binary]>=3.1" && python -m hail.vendor

RUN useradd -m -u 10001 hail && mkdir -p /data && chown hail:hail /data
USER hail
ENV HAIL_ANALYTICS_DIR=/data/analytics \
    HAIL_DOCUMENTS_DIR=/data/documents \
    HAIL_HOST=0.0.0.0 \
    HAIL_ALLOW_PUBLIC=1
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/api/health')"
CMD ["python", "-m", "hail"]
