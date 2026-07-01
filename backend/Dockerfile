FROM ghcr.io/astral-sh/uv:python3.12-bookworm

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-install-project

COPY . .

RUN uv sync --frozen

EXPOSE 8000

ENV PYTHONPATH="${PYTHONPATH}:/app"

CMD uv run uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload