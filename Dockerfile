FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
WORKDIR /app
COPY backend/pyproject.toml ./pyproject.toml
COPY backend/constraints-qualified.txt ./constraints-qualified.txt
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
RUN python -m pip install --no-cache-dir -c constraints-qualified.txt pip setuptools wheel \
    && python -m pip install --no-cache-dir -c constraints-qualified.txt . \
    && python -m pip check
# Application code and installed packages remain root-owned and read-only
# to the runtime user. Local development SQLite needs an explicit writable path.
RUN groupadd --gid 10001 aranya && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin aranya
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]