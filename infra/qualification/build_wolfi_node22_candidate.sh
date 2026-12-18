#!/bin/bash
# Verify official Node release provenance, then build and strictly scan an isolated Wolfi frontend.
# Synthetic qualification only; never publishes, promotes, deploys or authorizes release.
set -euo pipefail
test -d qualification
base=$(cat wolfi-qualification/base.txt)
printf '%s\n' "$base" | grep -E '^cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}$' >/dev/null
test -s wolfi-qualification/wolfi-base-signature-verification.json
runtime_tag=cgr.dev/chainguard/glibc-dynamic:latest
docker pull --platform linux/amd64 "$runtime_tag"
runtime_base=$(docker image inspect --format '{{index .RepoDigests 0}}' "$runtime_tag")
printf '%s\n' "$runtime_base" | grep -E '^cgr\.dev/chainguard/glibc-dynamic@sha256:[0-9a-f]{64}' >/dev/null
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$runtime_base")" = "linux/amd64"
cosign verify "$runtime_base" --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main > qualification/web-glibc-dynamic-base-signature-verification.json
cosign verify-attestation --type https://spdx.dev/Document --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main "$runtime_base" > qualification/web-glibc-dynamic-base-sbom-attestation.json
cosign verify-attestation --type https://slsa.dev/provenance/v1 --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main "$runtime_base" > qualification/web-glibc-dynamic-base-provenance-attestation.json
test -s qualification/web-glibc-dynamic-base-signature-verification.json
test -s qualification/web-glibc-dynamic-base-sbom-attestation.json
test -s qualification/web-glibc-dynamic-base-provenance-attestation.json
printf '%s\n' "$runtime_base" > qualification/web-glibc-dynamic-base.txt
base_archive="$RUNNER_TEMP/aranya-glibc-dynamic-base.tar"
docker save "$runtime_tag" -o "$base_archive"
base_archive_sha=$(sha256sum "$base_archive" | cut -d' ' -f1)
scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
mkdir -p "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache"
base_scan=0
docker run --rm -v "$base_archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL --format json --exit-code 1 --timeout 5m > qualification/web-glibc-dynamic-base-scan.json || base_scan=$?
docker run --rm -v "$base_archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-glibc-dynamic-base-sbom.cdx.json
test "$base_scan" = 0
base_image_id=$(docker image inspect --format '{{.Id}}' "$runtime_base")
base_user=$(docker image inspect --format '{{.Config.User}}' "$runtime_base")
test -n "$base_user" && test "$base_user" != "0"
printf '%s %s\n' "$base_image_id" "$base_user" > qualification/web-glibc-dynamic-base-image.txt
python3 infra/qualification/scan_archive_receipt.py "$base_archive" "$base_archive_sha" "$base_image_id" "$scanner" "$(git rev-parse HEAD)" qualification/web-glibc-dynamic-base-scan.json qualification/web-glibc-dynamic-base-sbom.cdx.json qualification/web-glibc-dynamic-base-scan-receipt.json
mkdir -p qualification/node-release
release_dir="$RUNNER_TEMP/aranya-node-release"
keys_dir="$RUNNER_TEMP/aranya-node-release-keys"
node_context=frontend/.aranya-node-runtime
cleanup() { rm -rf "$node_context" "$release_dir" "$keys_dir"; }
trap cleanup EXIT
rm -rf "$release_dir" "$keys_dir" "$node_context"
mkdir -p "$release_dir" "$node_context"

version=v22.23.5
archive="node-${version}-linux-x64.tar.xz"
expected="cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8"
keys_commit=aa9c60e03ede6da1e133786ee621a6083b3a5e71

git init -q "$keys_dir"
git -C "$keys_dir" remote add origin https://github.com/nodejs/release-keys.git
git -C "$keys_dir" fetch --depth=1 origin "$keys_commit"
git -C "$keys_dir" checkout --detach FETCH_HEAD
test "$(git -C "$keys_dir" rev-parse HEAD)" = "$keys_commit"
curl --fail --location --retry 3 --retry-all-errors \
  "https://api.github.com/repos/nodejs/release-keys/commits/$keys_commit" \
  -o qualification/web-wolfi-release-keys-commit.json
python3 - <<'PY'
import json
from pathlib import Path
doc=json.loads(Path("qualification/web-wolfi-release-keys-commit.json").read_text())
assert doc.get("sha")=="aa9c60e03ede6da1e133786ee621a6083b3a5e71"
assert doc.get("commit",{}).get("verification",{}).get("verified") is True
PY
keyring="$keys_dir/gpg-only-active-keys/pubring.kbx"
test -s "$keyring"

curl --fail --location --retry 3 --retry-all-errors \
  "https://nodejs.org/download/release/$version/SHASUMS256.txt.asc" \
  -o "$release_dir/SHASUMS256.txt.asc"
curl --fail --location --retry 3 --retry-all-errors \
  "https://nodejs.org/download/release/$version/$archive" \
  -o "$release_dir/$archive"
gpgv --status-fd 1 --keyring="$keyring" --output "$release_dir/SHASUMS256.txt" \
  < "$release_dir/SHASUMS256.txt.asc" > qualification/web-wolfi-node-signature-verification.txt 2>&1
test -s qualification/web-wolfi-node-signature-verification.txt
grep -F "$expected  $archive" "$release_dir/SHASUMS256.txt"
printf '%s  %s\n' "$expected" "$release_dir/$archive" | sha256sum --check -

tar -xJf "$release_dir/$archive" -C "$release_dir"
node_root="$release_dir/node-${version}-linux-x64"
test "$( "$node_root/bin/node" --version )" = "$version"
test "$( "$node_root/bin/npm" --version )" = "10.9.9"
ldd "$node_root/bin/node" | tee qualification/web-wolfi-node-ldd.txt
! grep -Fq "not found" qualification/web-wolfi-node-ldd.txt
cp -a "$node_root/." "$node_context/"

python3 - <<'PY'
import hashlib,json,os
from pathlib import Path
archive=Path(os.environ["RUNNER_TEMP"])/"aranya-node-release"/"node-v22.23.5-linux-x64.tar.xz"
release={
 "source":"https://nodejs.org/download/release/v22.23.5/node-v22.23.5-linux-x64.tar.xz",
 "version":"v22.23.5","npm_version":"10.9.9",
 "archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),
 "expected_signed_sha256":"cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8",
 "signature_file":"SHASUMS256.txt.asc",
 "signature_verification":"gpgv passed against pinned official Node release-keys keyring",
 "release_keys_repository":"https://github.com/nodejs/release-keys",
 "release_keys_commit":"aa9c60e03ede6da1e133786ee621a6083b3a5e71",
 "release_keys_commit_verified":True,
 "signature_status_file":"web-wolfi-node-signature-verification.txt",
 "production_authorized":False
}
Path("qualification/web-wolfi-node-release.json").write_text(json.dumps(release,sort_keys=True,indent=2)+"\n")
PY

docker build --platform linux/amd64 --build-arg BUILD_BASE="$base" --build-arg RUNTIME_BASE="$runtime_base" \
  --target build -t aranya-web-wolfi-node22-build -f frontend/Dockerfile.wolfi-node22 frontend
docker run --rm --entrypoint cat aranya-web-wolfi-node22-build /tmp/aranya-node22-build-packages.lock > qualification/web-wolfi-build-packages.lock
docker build --platform linux/amd64 --build-arg BUILD_BASE="$base" --build-arg RUNTIME_BASE="$runtime_base" \
  -t aranya-web-wolfi-node22-diagnostic -f frontend/Dockerfile.wolfi-node22 frontend

runtime=/opt/node/bin/node
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-build --version | tee qualification/web-wolfi-build-node-version.txt
test "$(cat qualification/web-wolfi-build-node-version.txt)" = "$version"
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-diagnostic -e '
const crypto=require("node:crypto"),tls=require("node:tls");
tls.createSecureContext();
if(crypto.createHash("sha256").update("ARANYA").digest("hex").length!==64)process.exit(1);
console.log(JSON.stringify({node:process.version,openssl:process.versions.openssl,uid:process.getuid(),gid:process.getgid(),production_authorized:false}));
' > qualification/web-wolfi-runtime.json
python3 - <<'PY'
import json
from pathlib import Path
runtime=json.loads(Path("qualification/web-wolfi-runtime.json").read_text())
assert runtime.get("node")=="v22.23.5"
assert runtime.get("uid")==65532 and runtime.get("gid")==65532
assert runtime.get("production_authorized") is False
PY
copy_cid=$(docker create aranya-web-wolfi-node22-diagnostic)
docker cp "$copy_cid:/app/package-lock.json" "$RUNNER_TEMP/aranya-node22-runtime-package-lock.json"
docker rm "$copy_cid" >/dev/null
cmp "$RUNNER_TEMP/aranya-node22-runtime-package-lock.json" frontend/package-lock.json

module_hash='const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");const rows=[];function walk(p){for(const e of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){const q=path.join(p,e.name),r=path.relative("/app/node_modules",q);if(e.isDirectory())walk(q);else if(e.isSymbolicLink())rows.push(r+" -> "+fs.readlinkSync(q));else if(e.isFile())rows.push(r+" "+crypto.createHash("sha256").update(fs.readFileSync(q)).digest("hex"));else throw Error("unsupported node_modules entry "+r)}}walk("/app/node_modules");process.stdout.write(crypto.createHash("sha256").update(rows.join("\\n")).digest("hex")+"\\n")'
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-build -e "$module_hash" > qualification/web-wolfi-node-modules-build.sha256
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-diagnostic -e "$module_hash" > qualification/web-wolfi-node-modules-runtime.sha256
cmp qualification/web-wolfi-node-modules-build.sha256 qualification/web-wolfi-node-modules-runtime.sha256

cid=$(docker run -d --network none --cap-drop ALL --security-opt no-new-privileges aranya-web-wolfi-node22-diagnostic)
trap 'if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi; cleanup' EXIT
ready=0
for i in $(seq 1 30); do
  if docker exec "$cid" "$runtime" -e 'fetch("http://127.0.0.1:3000/forest").then(async r=>{if(!r.ok||!(await r.text()).includes("Virtual Operations Centre"))process.exit(1)}).catch(()=>process.exit(1))'; then ready=1; break; fi
  sleep 1
done
test "$ready" = 1
docker rm -f "$cid" >/dev/null
cid=''

scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
archive="$RUNNER_TEMP/aranya-web-wolfi-node22.tar"
docker save aranya-web-wolfi-node22-diagnostic -o "$archive"
archive_sha=$(sha256sum "$archive" | cut -d' ' -f1)
mkdir -p "$RUNNER_TEMP/aranya-wolfi-node22-cache"
scan=0
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-wolfi-node22-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL --format json --exit-code 1 --timeout 5m > qualification/web-wolfi-scan.json || scan=$?
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-wolfi-node22-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-wolfi-sbom.cdx.json
python3 - <<'PY'
import json
from pathlib import Path
doc=json.loads(Path("qualification/web-wolfi-scan.json").read_text())
results=doc.get("Results")
assert isinstance(results,list) and any(r.get("Class")=="os-pkgs" and r.get("Type")=="wolfi" for r in results)
rows=[v for r in results for v in r.get("Vulnerabilities") or []]
print("WOLFI_NODE22_FRONTEND_SCAN "+json.dumps({"findings":len(rows),"diagnostic_only":True,"production_authorized":False},sort_keys=True))
assert not rows,"Refusing frontend image with HIGH/CRITICAL findings"
sbom=json.loads(Path("qualification/web-wolfi-sbom.cdx.json").read_text())
assert sbom.get("bomFormat")=="CycloneDX" and sbom.get("components")
PY
test "$scan" = 0
image=$(docker image inspect --format '{{.Id}}' aranya-web-wolfi-node22-diagnostic)
user=$(docker image inspect --format '{{.Config.User}}' aranya-web-wolfi-node22-diagnostic)
test "$user" = 65532:65532
printf '%s %s\n' "$image" "$user" > qualification/web-wolfi-image.txt
python3 infra/qualification/scan_archive_receipt.py "$archive" "$archive_sha" "$image" "$scanner" "$(git rev-parse HEAD)" qualification/web-wolfi-scan.json qualification/web-wolfi-sbom.cdx.json qualification/web-wolfi-scan-receipt.json
echo "WOLFI_NODE22_FRONTEND_STRICT_SCAN_PASSED (synthetic candidate only; no release authorization)"
 >/dev/null
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$runtime_base")" = "linux/amd64"
cosign verify "$runtime_base" --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main > qualification/web-glibc-dynamic-base-signature-verification.json
cosign verify-attestation --type https://spdx.dev/Document --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main "$runtime_base" > qualification/web-glibc-dynamic-base-sbom-attestation.json
cosign verify-attestation --type https://slsa.dev/provenance/v1 --certificate-oidc-issuer=https://token.actions.githubusercontent.com --certificate-identity=https://github.com/chainguard-images/images/.github/workflows/release.yaml@refs/heads/main "$runtime_base" > qualification/web-glibc-dynamic-base-provenance-attestation.json
test -s qualification/web-glibc-dynamic-base-signature-verification.json
test -s qualification/web-glibc-dynamic-base-sbom-attestation.json
test -s qualification/web-glibc-dynamic-base-provenance-attestation.json
printf '%s\n' "$runtime_base" > qualification/web-glibc-dynamic-base.txt
base_archive="$RUNNER_TEMP/aranya-glibc-dynamic-base.tar"
docker save "$runtime_base" -o "$base_archive"
base_archive_sha=$(sha256sum "$base_archive" | cut -d' ' -f1)
scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
mkdir -p "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache"
base_scan=0
docker run --rm -v "$base_archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL --format json --exit-code 1 --timeout 5m > qualification/web-glibc-dynamic-base-scan.json || base_scan=$?
docker run --rm -v "$base_archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-glibc-dynamic-trivy-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-glibc-dynamic-base-sbom.cdx.json
test "$base_scan" = 0
base_image_id=$(docker image inspect --format '{{.Id}}' "$runtime_base")
base_user=$(docker image inspect --format '{{.Config.User}}' "$runtime_base")
test -n "$base_user" && test "$base_user" != "0"
printf '%s %s\n' "$base_image_id" "$base_user" > qualification/web-glibc-dynamic-base-image.txt
python3 infra/qualification/scan_archive_receipt.py "$base_archive" "$base_archive_sha" "$base_image_id" "$scanner" "$(git rev-parse HEAD)" qualification/web-glibc-dynamic-base-scan.json qualification/web-glibc-dynamic-base-sbom.cdx.json qualification/web-glibc-dynamic-base-scan-receipt.json
mkdir -p qualification/node-release
release_dir="$RUNNER_TEMP/aranya-node-release"
keys_dir="$RUNNER_TEMP/aranya-node-release-keys"
node_context=frontend/.aranya-node-runtime
cleanup() { rm -rf "$node_context" "$release_dir" "$keys_dir"; }
trap cleanup EXIT
rm -rf "$release_dir" "$keys_dir" "$node_context"
mkdir -p "$release_dir" "$node_context"

version=v22.23.5
archive="node-${version}-linux-x64.tar.xz"
expected="cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8"
keys_commit=aa9c60e03ede6da1e133786ee621a6083b3a5e71

git init -q "$keys_dir"
git -C "$keys_dir" remote add origin https://github.com/nodejs/release-keys.git
git -C "$keys_dir" fetch --depth=1 origin "$keys_commit"
git -C "$keys_dir" checkout --detach FETCH_HEAD
test "$(git -C "$keys_dir" rev-parse HEAD)" = "$keys_commit"
curl --fail --location --retry 3 --retry-all-errors \
  "https://api.github.com/repos/nodejs/release-keys/commits/$keys_commit" \
  -o qualification/web-wolfi-release-keys-commit.json
python3 - <<'PY'
import json
from pathlib import Path
doc=json.loads(Path("qualification/web-wolfi-release-keys-commit.json").read_text())
assert doc.get("sha")=="aa9c60e03ede6da1e133786ee621a6083b3a5e71"
assert doc.get("commit",{}).get("verification",{}).get("verified") is True
PY
keyring="$keys_dir/gpg-only-active-keys/pubring.kbx"
test -s "$keyring"

curl --fail --location --retry 3 --retry-all-errors \
  "https://nodejs.org/download/release/$version/SHASUMS256.txt.asc" \
  -o "$release_dir/SHASUMS256.txt.asc"
curl --fail --location --retry 3 --retry-all-errors \
  "https://nodejs.org/download/release/$version/$archive" \
  -o "$release_dir/$archive"
gpgv --status-fd 1 --keyring="$keyring" --output "$release_dir/SHASUMS256.txt" \
  < "$release_dir/SHASUMS256.txt.asc" > qualification/web-wolfi-node-signature-verification.txt 2>&1
test -s qualification/web-wolfi-node-signature-verification.txt
grep -F "$expected  $archive" "$release_dir/SHASUMS256.txt"
printf '%s  %s\n' "$expected" "$release_dir/$archive" | sha256sum --check -

tar -xJf "$release_dir/$archive" -C "$release_dir"
node_root="$release_dir/node-${version}-linux-x64"
test "$( "$node_root/bin/node" --version )" = "$version"
test "$( "$node_root/bin/npm" --version )" = "10.9.9"
ldd "$node_root/bin/node" | tee qualification/web-wolfi-node-ldd.txt
! grep -Fq "not found" qualification/web-wolfi-node-ldd.txt
cp -a "$node_root/." "$node_context/"

python3 - <<'PY'
import hashlib,json,os
from pathlib import Path
archive=Path(os.environ["RUNNER_TEMP"])/"aranya-node-release"/"node-v22.23.5-linux-x64.tar.xz"
release={
 "source":"https://nodejs.org/download/release/v22.23.5/node-v22.23.5-linux-x64.tar.xz",
 "version":"v22.23.5","npm_version":"10.9.9",
 "archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),
 "expected_signed_sha256":"cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8",
 "signature_file":"SHASUMS256.txt.asc",
 "signature_verification":"gpgv passed against pinned official Node release-keys keyring",
 "release_keys_repository":"https://github.com/nodejs/release-keys",
 "release_keys_commit":"aa9c60e03ede6da1e133786ee621a6083b3a5e71",
 "release_keys_commit_verified":True,
 "signature_status_file":"web-wolfi-node-signature-verification.txt",
 "production_authorized":False
}
Path("qualification/web-wolfi-node-release.json").write_text(json.dumps(release,sort_keys=True,indent=2)+"\n")
PY
cp wolfi-qualification/wolfi-base-signature-verification.json qualification/web-wolfi-base-signature-verification.json
printf '%s\n' "$base" > qualification/web-wolfi-base.txt

docker build --platform linux/amd64 --build-arg BASE="$base" \
  --target build -t aranya-web-wolfi-node22-build -f frontend/Dockerfile.wolfi-node22 frontend
docker build --platform linux/amd64 --build-arg BASE="$base" \
  -t aranya-web-wolfi-node22-diagnostic -f frontend/Dockerfile.wolfi-node22 frontend

runtime=/opt/node/bin/node
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-build --version | tee qualification/web-wolfi-build-node-version.txt
test "$(cat qualification/web-wolfi-build-node-version.txt)" = "$version"
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-diagnostic -e '
const crypto=require("node:crypto"),tls=require("node:tls");
tls.createSecureContext();
if(crypto.createHash("sha256").update("ARANYA").digest("hex").length!==64)process.exit(1);
console.log(JSON.stringify({node:process.version,openssl:process.versions.openssl,uid:process.getuid(),gid:process.getgid(),production_authorized:false}));
' > qualification/web-wolfi-runtime.json
python3 - <<'PY'
import json
from pathlib import Path
runtime=json.loads(Path("qualification/web-wolfi-runtime.json").read_text())
assert runtime.get("node")=="v22.23.5"
assert runtime.get("uid")==65532 and runtime.get("gid")==65532
assert runtime.get("production_authorized") is False
PY
docker run --rm --entrypoint cat aranya-web-wolfi-node22-diagnostic /app/package-lock.json | cmp frontend/package-lock.json -

module_hash='const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");const rows=[];function walk(p){for(const e of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){const q=path.join(p,e.name),r=path.relative("/app/node_modules",q);if(e.isDirectory())walk(q);else if(e.isSymbolicLink())rows.push(r+" -> "+fs.readlinkSync(q));else if(e.isFile())rows.push(r+" "+crypto.createHash("sha256").update(fs.readFileSync(q)).digest("hex"));else throw Error("unsupported node_modules entry "+r)}}walk("/app/node_modules");process.stdout.write(crypto.createHash("sha256").update(rows.join("\\n")).digest("hex")+"\\n")'
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-build -e "$module_hash" > qualification/web-wolfi-node-modules-build.sha256
docker run --rm --network none --entrypoint "$runtime" aranya-web-wolfi-node22-diagnostic -e "$module_hash" > qualification/web-wolfi-node-modules-runtime.sha256
cmp qualification/web-wolfi-node-modules-build.sha256 qualification/web-wolfi-node-modules-runtime.sha256

cid=$(docker run -d --network none --cap-drop ALL --security-opt no-new-privileges aranya-web-wolfi-node22-diagnostic)
trap 'if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi; cleanup' EXIT
ready=0
for i in $(seq 1 30); do
  if docker exec "$cid" "$runtime" -e 'fetch("http://127.0.0.1:3000/forest").then(async r=>{if(!r.ok||!(await r.text()).includes("Virtual Operations Centre"))process.exit(1)}).catch(()=>process.exit(1))'; then ready=1; break; fi
  sleep 1
done
test "$ready" = 1
docker rm -f "$cid" >/dev/null
cid=''

scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
archive="$RUNNER_TEMP/aranya-web-wolfi-node22.tar"
docker save aranya-web-wolfi-node22-diagnostic -o "$archive"
archive_sha=$(sha256sum "$archive" | cut -d' ' -f1)
mkdir -p "$RUNNER_TEMP/aranya-wolfi-node22-cache"
scan=0
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-wolfi-node22-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL --format json --exit-code 1 --timeout 5m > qualification/web-wolfi-scan.json || scan=$?
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-wolfi-node22-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-wolfi-sbom.cdx.json
python3 - <<'PY'
import json
from pathlib import Path
doc=json.loads(Path("qualification/web-wolfi-scan.json").read_text())
results=doc.get("Results")
assert isinstance(results,list) and any(r.get("Class")=="os-pkgs" and r.get("Type")=="wolfi" for r in results)
rows=[v for r in results for v in r.get("Vulnerabilities") or []]
print("WOLFI_NODE22_FRONTEND_SCAN "+json.dumps({"findings":len(rows),"diagnostic_only":True,"production_authorized":False},sort_keys=True))
assert not rows,"Refusing frontend image with HIGH/CRITICAL findings"
sbom=json.loads(Path("qualification/web-wolfi-sbom.cdx.json").read_text())
assert sbom.get("bomFormat")=="CycloneDX" and sbom.get("components")
PY
test "$scan" = 0
image=$(docker image inspect --format '{{.Id}}' aranya-web-wolfi-node22-diagnostic)
user=$(docker image inspect --format '{{.Config.User}}' aranya-web-wolfi-node22-diagnostic)
test "$user" = 65532:65532
printf '%s %s\n' "$image" "$user" > qualification/web-wolfi-image.txt
python3 infra/qualification/scan_archive_receipt.py "$archive" "$archive_sha" "$image" "$scanner" "$(git rev-parse HEAD)" qualification/web-wolfi-scan.json qualification/web-wolfi-sbom.cdx.json qualification/web-wolfi-scan-receipt.json
echo "WOLFI_NODE22_FRONTEND_STRICT_SCAN_PASSED (synthetic candidate only; no release authorization)"
