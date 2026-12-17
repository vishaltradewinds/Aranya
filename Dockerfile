ARG PYTHON_BASE=python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
FROM ${PYTHON_BASE} AS legacy
# Upgrade OS packages with available security fixes in the retained scan.
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade libssl3t64 openssl openssl-provider-legacy libzstd1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml ./pyproject.toml
COPY backend/constraints-qualified.txt ./constraints-qualified.txt
COPY backend/requirements-qualified-linux-x86_64.txt ./requirements-qualified-linux-x86_64.txt
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
# Fetch and install only the hash-verified Linux x86_64 CPython wheels.
RUN test "$(uname -m)" = x86_64 \
    && python -m pip download --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r requirements-qualified-linux-x86_64.txt -d /tmp/aranya-wheels \
    && python -m pip install --no-index --find-links=/tmp/aranya-wheels --require-hashes --force-reinstall --no-deps -r requirements-qualified-linux-x86_64.txt \
    && python -m pip install --no-index --no-build-isolation --no-deps . \
    && rm -rf /tmp/aranya-wheels \
    && python -m pip check \
    && rm -f /usr/local/lib/python3.11/ensurepip/_bundled/setuptools-*.whl
# Application code and installed packages remain root-owned and read-only
# to the runtime user. Local development SQLite needs an explicit writable path.
RUN groupadd --gid 10001 aranya && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin aranya
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]