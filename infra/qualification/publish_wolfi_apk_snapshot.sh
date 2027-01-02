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
test -d "$bundle"
python3 infra/qualification/wolfi_apk_snapshot.py verify --input "$bundle" --lock "$lock"
# The tag is unique per workflow attempt. The immutable digest, not the tag,
# is the canonical reference and is emitted for downstream pinning.
owner="${GITHUB_REPOSITORY%%/*}"
repo_name="${GITHUB_REPOSITORY##*/}"
image="ghcr.io/$owner/$repo_name-wolfi-apk-snapshot"
tag="capture-$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
printf '%s' "$GHCR_TOKEN" | oras login ghcr.io --username "${GITHUB_ACTOR:?}" --password-stdin
oras push "$image:$tag" \
  "$bundle/manifest.json:application/vnd.aranya.wolfi-apk-snapshot.manifest.v1+json" \
  "$bundle/metadata/APKINDEX.tar.gz:application/vnd.wolfi.apkindex.v1+gzip" \
  "$bundle/metadata/repository-metadata.json:application/vnd.aranya.wolfi-repository-metadata.v1+json" \
  "$bundle/packages/:application/vnd.aranya.wolfi-apk-package.v1"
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
