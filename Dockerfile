# Bruges af både api og testsites. compose.yaml bestemmer, hvilken kommando der kører.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1

# Pakker og browser først. Så bliver de genbrugt fra cachen, når kun koden ændrer sig.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
# libatomic1 skal bruges af Playwright selv. --with-deps henter resten af det, Chromium mangler.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

COPY agent agent
COPY eval eval
COPY server server
COPY testsites testsites

# Browseren skal ikke køre som root.
RUN useradd --create-home app
USER app
CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000"]
