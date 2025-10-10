FROM python:3.14-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip setuptools wheel

COPY pyproject.toml README.md ./
COPY suride ./suride
COPY main.py ./

RUN pip install --no-cache-dir .


FROM python:3.14-slim AS runtime

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    FLASK_RUN_HOST="0.0.0.0" \
    FLASK_RUN_PORT="5000" \
    SURIDE_PCAP_LIBRARY="/data/library" \
    GUNICORN_CMD_ARGS="--bind 0.0.0.0:5000 --workers 2 --threads 4 --timeout 120 --worker-tmp-dir /dev/shm --access-logfile - --error-logfile - --log-level debug"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    suricata \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system app \
    && useradd --system --create-home --gid app app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/main.py /app/main.py
COPY --from=builder /app/suride /app/suride
COPY README.md ./

RUN mkdir -p /data/library /var/log/suricata \
    && chown -R app:app /data /var/log/suricata /app

VOLUME ["/data"]


HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD curl --fail http://127.0.0.1:5000/ || exit 1

USER app

CMD ["gunicorn", "suride.web:create_app()"]
