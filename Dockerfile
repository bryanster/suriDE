FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    UV_INSTALL_DIR=/root/.local/bin \
    PATH="${UV_INSTALL_DIR}:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/install.sh | sh

WORKDIR /app

COPY pyproject.toml README.md ./
COPY suride ./suride
COPY main.py ./

RUN python -m venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="${VIRTUAL_ENV}/bin:$PATH"

RUN uv pip install --upgrade pip \
    && uv pip install .


FROM python:3.11-slim AS runtime

ENV PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        suricata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/main.py /app/main.py
COPY --from=builder /app/suride /app/suride
COPY README.md ./

ENV FLASK_RUN_HOST=0.0.0.0 \
    FLASK_RUN_PORT=5000

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "suride.web:create_app()"]
