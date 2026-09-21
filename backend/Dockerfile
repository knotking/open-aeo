FROM python:3.12-slim

WORKDIR /app

# Installed before the rest of the source so this layer is cached unless
# pyproject.toml or the open_aeo/ package itself changes (e.g. editing tests/ or
# scripts/ won't force a reinstall).
COPY pyproject.toml ./
COPY open_aeo ./open_aeo
RUN pip install --no-cache-dir -e ".[dev]"

# js_renderer.py needs an actual browser binary, not just the playwright package —
# --with-deps also pulls the apt packages Chromium needs on a bare python:3.12-slim
# image (fonts, GTK libs, etc.).
RUN playwright install --with-deps chromium

COPY . .

EXPOSE 8000

# --reload watches the bind-mounted source (see docker-compose.yml) the same way
# `uvicorn --reload` does in local dev — edits on the host take effect without a
# rebuild.
CMD ["uvicorn", "open_aeo.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
