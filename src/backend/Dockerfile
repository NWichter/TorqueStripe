FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY app ./app
ENV PATH="/app/.venv/bin:$PATH"
ENV SFS_INDEX_DIR=/data/index
EXPOSE 8000
CMD ["sh", "-c", "(python -m app.ingest build || echo ingest failed) & exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
