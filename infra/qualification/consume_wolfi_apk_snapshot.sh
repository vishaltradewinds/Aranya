#!/usr/bin/env bash
# Retrieve and authenticate a digest-addressed Wolfi APK snapshot before Docker build.
set -euo pipefail
: "${SNAPSHOT_REF:?Set SNAPSHOT_REF to the published GHCR reference ending in @sha256:<64 hex>}"
: "${EXPECTED_WORKFLOW_REF:?Set EXPECTED_WORKFLOW_REF to the exact trusted Git ref, e.g. refs/heads/<branch>}"
: "${SNAPSHOT_OUTPUT_DIR:?Set SNAPSHOT_OUTPUT_DIR to an empty output directory}"
: "${GITHUB_REPOSITORY:?GitHub repository context required}"
[[ "$SNAPSHOT_REF" =~ ^ghcr\.io/vishaltradewinds/aranya-wolfi-apk-snapshot@sha256:[0-9a-f]{64}$ ]]
[[ "$EXPECTED_WORKFLOW_REF" =~ ^refs/(heads|tags)/[A-Za-z0-9._/-]+$ ]]
test ! -e "$SNAPSHOT_OUTPUT_DIR" || { test -d "$SNAPSHOT_OUTPUT_DIR" && test -z "$(find "$SNAPSHOT_OUTPUT_DIR" -mindepth 1 -maxdepth 1 -print -quit)"; }
command -v cosign >/dev/null
command -v oras >/dev/null
command -v python3 >/dev/null
if [[ -n "${GHCR_TOKEN:-}" ]]; then
  printf '%s' "$GHCR_TOKEN" | oras login ghcr.io --username "${GITHUB_ACTOR:?GitHub actor required}" --password-stdin
fi
identity="https://github.com/$GITHUB_REPOSITORY/.github/workflows/wolfi-apk-snapshot-publish.yml@$EXPECTED_WORKFLOW_REF"
# Verify the exact digest and the dedicated workflow identity before pulling bytes.
cosign verify "$SNAPSHOT_REF" \
  --certificate-oidc-issuer=https://token.actions.githubusercontent.com \
  --certificate-identity="$identity" >/dev/null
mkdir -p "$SNAPSHOT_OUTPUT_DIR/.download"
oras pull "$SNAPSHOT_REF" --output "$SNAPSHOT_OUTPUT_DIR/.download"
mapfile -t archives < <(find "$SNAPSHOT_OUTPUT_DIR/.download" -maxdepth 1 -type f -name '*.tar.gz' -print)
test "${#archives[@]}" -eq 1
python3 - "${archives[0]}" "$SNAPSHOT_OUTPUT_DIR" <<'PY'
import pathlib,sys,tarfile,shutil
archive=pathlib.Path(sys.argv[1])
target=pathlib.Path(sys.argv[2]).resolve()
with tarfile.open(archive,"r:gz") as tf:
    members=tf.getmembers()
    if not members: raise SystemExit("empty snapshot archive")
    seen=set()
    for m in members:
        p=pathlib.PurePosixPath(m.name)
        if p.is_absolute() or not p.parts or any(x in ("",".","..") for x in p.parts):
            raise SystemExit("unsafe archive path")
        if m.name in seen: raise SystemExit("duplicate archive path")
        seen.add(m.name)
        if not (m.isfile() or m.isdir()): raise SystemExit("links/devices are forbidden in snapshot archive")
        destination=(target / pathlib.Path(*p.parts)).resolve()
        if target not in destination.parents and destination != target:
            raise SystemExit("archive path escapes destination")
    for m in members:
        destination=target / pathlib.Path(*pathlib.PurePosixPath(m.name).parts)
        if m.isdir():
            destination.mkdir(parents=True,exist_ok=True)
        else:
            destination.parent.mkdir(parents=True,exist_ok=True)
            source=tf.extractfile(m)
            if source is None: raise SystemExit("unreadable archive member")
            with source, destination.open("xb") as output: shutil.copyfileobj(source,output)
PY
rm -rf "$SNAPSHOT_OUTPUT_DIR/.download"
python3 infra/qualification/wolfi_apk_snapshot.py verify \
  --input "$SNAPSHOT_OUTPUT_DIR" \
  --lock infra/qualification/wolfi-api-os-packages.lock \
  --python-wheel-lock backend/requirements-qualified-linux-x86_64.txt
python3 - "$SNAPSHOT_OUTPUT_DIR/.aranya-snapshot-verification.json" "$SNAPSHOT_REF" "$identity" <<'PY'
import json,sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({
 "schema":"aranya.wolfi-snapshot-consumer-receipt.v1",
 "snapshot_ref":sys.argv[2],
 "cosign_identity":sys.argv[3],
 "cosign_oidc_issuer":"https://token.actions.githubusercontent.com",
 "cosign_verified_before_pull":True,
 "structural_verification":"passed",
 "apk_signature_verification":"pending-in-image",
 "network_package_fallback":False
},sort_keys=True,indent=2)+"\\n")
PY
echo "Authenticated snapshot staged at $SNAPSHOT_OUTPUT_DIR"
