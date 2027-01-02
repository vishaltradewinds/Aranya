# Debian baseline retained only for diagnostic comparisons and test fixtures.
ARG PYTHON_BASE=python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
ARG BASE=cgr.dev/chainguard/wolfi-base@sha256:349d1adbd25aa286f696c7b98fecf82e61949dffb6bc10f408958125ef678464

FROM ${PYTHON_BASE} AS legacy
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade libssl3t64 openssl openssl-provider-legacy libzstd1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml ./pyproject.toml
COPY backend/constraints-qualified.txt ./constraints-qualified.txt
COPY backend/requirements-qualified-linux-x86_64.txt ./requirements-qualified-linux-x86_64.txt
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
RUN test "$(uname -m)" = x86_64 \
    && python -m pip download --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r requirements-qualified-linux-x86_64.txt -d /tmp/aranya-wheels \
    && python -m pip install --no-index --find-links=/tmp/aranya-wheels --require-hashes --force-reinstall --no-deps -r requirements-qualified-linux-x86_64.txt \
    && python -m pip install --no-index --no-build-isolation --no-deps . \
    && rm -rf /tmp/aranya-wheels \
    && python -m pip check \
    && rm -f /usr/local/lib/python3.11/ensurepip/_bundled/setuptools-*.whl
RUN groupadd --gid 10001 aranya && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin aranya
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]

# Selected API runtime: immutable Wolfi base and evidence-locked OS package inventory.
FROM ${BASE} AS os
USER 0
ARG WOLFI_APK_SNAPSHOT_REF
COPY infra/qualification/wolfi-api-os-packages.lock /tmp/wolfi-api-os-packages.lock
COPY backend/requirements-qualified-linux-x86_64.txt /tmp/aranya-python-wheel-lock.txt
COPY snapshot-input /opt/aranya-wolfi-snapshot
RUN set -eux; \
    test -s /opt/aranya-wolfi-snapshot/.aranya-snapshot-verification.json; \
    test -n "$WOLFI_APK_SNAPSHOT_REF"; \
    grep -Fq "\"snapshot_ref\": \"$WOLFI_APK_SNAPSHOT_REF\"" /opt/aranya-wolfi-snapshot/.aranya-snapshot-verification.json; \
    grep -Fq '"schema": "aranya.wolfi-snapshot-consumer-receipt.v1"' /opt/aranya-wolfi-snapshot/.aranya-snapshot-verification.json; \
    grep -Fq '"cosign_verified_before_pull": true' /opt/aranya-wolfi-snapshot/.aranya-snapshot-verification.json; \
    grep -Fq '"network_package_fallback": false' /opt/aranya-wolfi-snapshot/.aranya-snapshot-verification.json; \
    for key in /opt/aranya-wolfi-snapshot/keys/*; do \
      test -f "$key"; name="$(basename "$key")"; \
      if test -e "/etc/apk/keys/$name"; then cmp "$key" "/etc/apk/keys/$name"; \
      else cp "$key" "/etc/apk/keys/$name"; fi; \
    done; \
    for package in /opt/aranya-wolfi-snapshot/packages/*.apk; do test -f "$package"; apk verify "$package"; done; \
    apk add --no-network --no-cache /opt/aranya-wolfi-snapshot/packages/*.apk; \
    apk info -v | sort > /tmp/wolfi-api-os-packages.actual; \
    diff -u /tmp/wolfi-api-os-packages.lock /tmp/wolfi-api-os-packages.actual; \
    python3.11 -c 'import sys,os,hashlib,json; assert sys.version_info[:2]==(3,11); assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc "); m=json.load(open("/opt/aranya-wolfi-snapshot/metadata/python-wheelhouse-manifest.json")); assert m["requirements_lock_sha256"]==hashlib.sha256(open("/tmp/aranya-python-wheel-lock.txt","rb").read()).hexdigest()'; \
    rm -f /tmp/wolfi-api-os-packages.lock /tmp/wolfi-api-os-packages.actual /tmp/aranya-python-wheel-lock.txt
FROM os AS build
WORKDIR /app
COPY backend/pyproject.toml backend/constraints-qualified.txt backend/requirements-qualified-linux-x86_64.txt backend/alembic.ini ./
COPY backend/app ./app
COPY backend/alembic ./alembic
RUN set -eux; \
    pip_wheel="$(find /usr/share/python-wheels -maxdepth 1 -type f -name 'pip-*.whl' -print -quit)"; \
    test -n "$pip_wheel"; \
    PYTHONPATH="$pip_wheel" python3.11 -m pip --version; \
    python3.11 -m venv --without-pip /opt/aranya; \
    PYTHONPATH="$pip_wheel" python3.11 -m pip --python /opt/aranya/bin/python install --no-index --find-links=/opt/aranya-wolfi-snapshot/wheels --require-hashes --no-deps -r requirements-qualified-linux-x86_64.txt; \
    /opt/aranya/bin/python -m pip install --no-index --no-build-isolation --no-deps .; \
    /opt/aranya/bin/python -m pip check; \
    /opt/aranya/bin/python -m pip uninstall -y setuptools wheel; \
    /opt/aranya/bin/python -m pip uninstall -y pip; \
    python3.11 -c 'import sys,ssl,sqlite3; print(sys.version); print(ssl.OPENSSL_VERSION); print(sqlite3.sqlite_version)' > /app/builder-runtime.txt
FROM os
WORKDIR /app
COPY --from=build /opt/aranya /opt/aranya
COPY --from=build /app/app /app/app
COPY --from=build /app/alembic /app/alembic
COPY --from=build /app/alembic.ini /app/constraints-qualified.txt /app/requirements-qualified-linux-x86_64.txt /app/pyproject.toml /app/builder-runtime.txt /app/
ENV PATH=/opt/aranya/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
