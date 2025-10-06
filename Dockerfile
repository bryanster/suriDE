FROM python:3.11-slim as base

ENV PIP_NO_CACHE_DIR=1 \
    UV_INSTALL_DIR=/root/.local/bin \
    PATH="${UV_INSTALL_DIR}:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        suricata \
    && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/install.sh | sh

WORKDIR /app

COPY pyproject.toml README.md ./
COPY suride ./suride
COPY main.py ./

RUN uv venv
ENV VIRTUAL_ENV=/app/.venv
ENV PATH="${VIRTUAL_ENV}/bin:$PATH"

RUN uv pip install -e .

ENV FLASK_RUN_HOST=0.0.0.0 \
    FLASK_RUN_PORT=5000

EXPOSE 5000

CMD ["python", "main.py"]
