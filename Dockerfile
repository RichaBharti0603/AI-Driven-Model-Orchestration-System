FROM node:22-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    M2G_ENV=production \
    M2G_API_HOST=0.0.0.0 \
    M2G_OUTPUT_DIR=/tmp/m2g-output \
    M2G_REA_ENABLED=0 \
    M2G_ENABLE_REMOTE_OPERATIONS=0

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates gosu python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 m2g \
    && useradd --system --uid 10001 --gid m2g --create-home --home-dir /home/m2g m2g \
    && python3 -m venv /opt/venv

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && npm install --global opencode-ai@1.19.6

COPY --chown=m2g:m2g m2g/ ./m2g/
COPY --chown=m2g:m2g frontend/ ./frontend/
COPY --chown=m2g:m2g opencode.production.json ./opencode.json
COPY docker-entrypoint.sh /usr/local/bin/m2g-entrypoint
RUN chmod 0755 /usr/local/bin/m2g-entrypoint \
    && mkdir -p /tmp/m2g-output \
    && chown -R m2g:m2g /app /opt/venv /tmp/m2g-output

ENTRYPOINT ["/usr/local/bin/m2g-entrypoint"]
CMD ["python", "-m", "m2g.web_api"]
