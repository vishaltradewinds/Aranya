#!/usr/bin/env bash
# Publish an already captured and independently reviewed snapshot bundle.
# This script never resolves packages or creates signing credentials.
set -euo pipefail
: "${GITHUB_REPOSITORY:?GitHub repository context required}"
: "${GITHUB_SHA:?Source commit required}"
: "${GITHUB_RUN_ID:?Run ID required}"
: "${GITHUB_RUN_ATTEMPT:?Run attempt required}"
: "${GITHUB_OUTPUT:?GitHub output file required}"
: "${GITHUB_REF:?Dispatch ref required}"
: "${GHCR_TOKEN:?GHCR token required}"
command -v oras >/dev/null
command -v cosign >/dev/null
bundle="${1:?Usage: publish_wolfi_apk_snapshot.sh BUNDLE_DIR}"
lock="${2:-infra/qualification/wolfi-api-os-packages.lock}"
wheel_lock="${3:-backend/requirements-qualified-linux-x86_64.txt}"
test -d "$bundle"
python3 infra/qualification/wolfi_apk_snapshot.py verify --input "$bundle" --lock "$lock" --python-wheel-lock "$wheel_lock"
# The tag is unique per workflow attempt. The immutable digest, not the tag,
# is the canonical reference and is emitted for downstream pinning.
owner="${GITHUB_REPOSITORY%%/*}"
repo_name="${GITHUB_REPOSITORY##*/}"
owner="${owner,,}"
repo_name="${repo_name,,}"
image="ghcr.io/$owner/$repo_name-wolfi-apk-snapshot"
tag="capture-$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
printf '%s' "$GHCR_TOKEN" | oras login ghcr.io --username "${GITHUB_ACTOR:?}" --password-stdin
# Publish one complete bundle layer so keys, metadata, inventory and every APK
# are retained together. GNU tar/gzip produce a stable archive representation.
archive="${RUNNER_TEMP:-/tmp}/aranya-wolfi-snapshot-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT.tar.gz"
test -s "$bundle/manifest.json"
test -s "$bundle/package-inventory.json"
test -s "$bundle/metadata/APKINDEXES.tar.gz"
test -s "$bundle/metadata/repository-metadata.json"
test -d "$bundle/keys" && find "$bundle/keys" -maxdepth 1 -type f -print -quit | grep -q .
test -d "$bundle/packages" && find "$bundle/packages" -maxdepth 1 -type f -name '*.apk' -print -quit | grep -q .
test -d "$bundle/wheels" && find "$bundle/wheels" -maxdepth 1 -type f -name '*.whl' -print -quit | grep -q .
test -s "$bundle/metadata/python-wheelhouse-manifest.json"
tar --sort=name --mtime='@0' --owner=0 --group=0 --numeric-owner \
  -cf - -C "$bundle" manifest.json package-inventory.json metadata keys packages wheels | gzip -n > "$archive"
test -s "$archive"
oras push "$image:$tag" \
  "$archive:application/vnd.aranya.wolfi-apk-snapshot.bundle.v1+gzip"
digest=$(oras manifest fetch "$image:$tag" --descriptor | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["digest"])')
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
ref="$image@$digest"
cosign sign --yes "$ref"
cosign verify "$ref" \
  --certificate-oidc-issuer=https://token.actions.githubusercontent.com \
  --certificate-identity="https://github.com/$GITHUB_REPOSITORY/.github/workflows/wolfi-apk-snapshot-publish.yml@$GITHUB_REF"
printf 'snapshot_ref=%s\n' "$ref" >> "$GITHUB_OUTPUT"
printf 'snapshot_digest=%s\n' "$digest" >> "$GITHUB_OUTPUT"
printf 'snapshot_tag=%s\n' "$tag" >> "$GITHUB_OUTPUT"
echo "Published and keylessly signed $ref"
