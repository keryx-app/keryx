FROM ghcr.io/astral-sh/uv:python3.12-bookworm

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-install-project

COPY . .

RUN uv sync --frozen

EXPOSE 8000
EXPOSE 5678

ENV PYTHONPATH="${PYTHONPATH}:/app"

CMD ["sh", "-c", "if [ \"$DEBUG\" = \"true\" ]; then uv run python -m debugpy --listen 0.0.0.0:5678 --wait-for-client -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload; else uv run uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload; fi"]