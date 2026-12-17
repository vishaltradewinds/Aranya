#!/bin/bash
# Isolated diagnostic candidate; never replaces pinned or deployed images.
set -euo pipefail
test -n "$RUNNER_TEMP"
test -d qualification
python -m unittest discover -s infra/qualification -p test_openssl_contract.py -v 2>&1 | tee qualification/openssl-contract-tests.txt
docker image inspect aranya-web-candidate aranya-api-qualification >/dev/null
work=$(mktemp -d "$RUNNER_TEMP/aranya-openssl.XXXXXX")
basecid=''
newcid=''
livecid=''
cleanup() {
    for cid in "$basecid" "$newcid" "$livecid"; do
        if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi
    done
    sudo rm -rf "$work"
}
trap cleanup EXIT
mkdir -p "$work/context/overlay"
# APT authenticates the repository index and checks the downloaded package
# hash. Independently compare the exact SHA256 advertised by that index.
docker run --rm --user 0 -v "$work:/out" --entrypoint sh aranya-api-qualification -ec '
    . /etc/os-release
    test "$VERSION_CODENAME" = trixie
    test "$(dpkg --print-architecture)" = amd64
    apt-get -o Acquire::AllowInsecureRepositories=false -o Acquire::AllowDowngradeToInsecureRepositories=false -o APT::Update::Error-Mode=any update -qq
    cd /out
    apt-cache show libssl3t64=3.5.10-1~deb13u1 > package-index.txt
    apt-get download libssl3t64=3.5.10-1~deb13u1 >&2
    set -- libssl3t64_*_amd64.deb
    test "$#" = 1
    test -f "$1"
    expected=$(sed -n "s/^SHA256: //p" package-index.txt | sort -u)
    test "$(printf "%s" "$expected" | wc -c)" = 64
    printf "%s  %s\n" "$expected" "$1" | sha256sum -c -
    sha256sum "$1" > package.sha256
    dpkg-deb -x "$1" context/overlay
    dpkg-deb -e "$1" control
    mkdir -p context/overlay/var/lib/dpkg/status.d
    dpkg-deb --field "$1" > context/overlay/var/lib/dpkg/status.d/libssl3t64
    cp control/md5sums context/overlay/var/lib/dpkg/status.d/libssl3t64.md5sums
    dpkg-deb --contents "$1" > package-contents.txt
    chmod -R a+rX /out/context /out/control
'
cp "$work/package-index.txt" qualification/openssl-package-index.txt
cp "$work/package.sha256" qualification/openssl-package.sha256
cp "$work/package-contents.txt" qualification/openssl-package-contents.txt
basecid=$(docker create aranya-web-candidate)
docker export "$basecid" -o "$work/original.tar"
python infra/qualification/verify_openssl_overlay.py source "$work/original.tar" "$work/context/overlay" | tee qualification/openssl-source-verification.json
if python -c 'import json,sys; d=json.load(open(sys.argv[1])); raise SystemExit(0 if d.get("already_patched_base") is True else 1)' qualification/openssl-source-verification.json; then
    # The authenticated package is already installed in the exact base image.
    # Reuse it unchanged; do not copy an overlay or manufacture a new image layer.
    docker tag aranya-web-candidate aranya-web-openssl-diagnostic
    printf 'AUTHENTICATED_BASE_ALREADY_PATCHED_NO_OVERLAY\n' > qualification/openssl-base-state.txt
else
    cat > "$work/context/Dockerfile" <<'DOCKERFILE'
FROM aranya-web-candidate
COPY --chown=0:0 overlay/ /
USER 65532:65532
DOCKERFILE
    docker build --network none -t aranya-web-openssl-diagnostic "$work/context"
    printf 'AUTHENTICATED_PACKAGE_OVERLAY_APPLIED\n' > qualification/openssl-base-state.txt
fi
newcid=$(docker create aranya-web-openssl-diagnostic)
docker export "$newcid" -o "$work/candidate.tar"
python infra/qualification/verify_openssl_overlay.py candidate "$work/candidate.tar" "$work/context/overlay" "$work/original.tar" | tee qualification/openssl-candidate-verification.json
docker image inspect --format '{{.Id}} {{.Config.User}}' aranya-web-openssl-diagnostic > qualification/web-openssl-image.txt
docker run --rm --network none aranya-web-openssl-diagnostic -e 'const c=require("node:crypto"); const t=require("node:tls"); if(process.getuid()!==65532||c.createHash("sha256").update("ARANYA").digest("hex").length!==64)process.exit(1); t.createSecureContext(); console.log(JSON.stringify({node:process.version,openssl:process.versions.openssl,uid:process.getuid()}))' | tee qualification/web-openssl-node.json
livecid=$(docker run -d --network none --cap-drop ALL --security-opt no-new-privileges aranya-web-openssl-diagnostic)
ready=0
for i in $(seq 1 30); do
    if docker exec "$livecid" /nodejs/bin/node -e 'fetch("http://127.0.0.1:3000/forest").then(async r=>{if(!r.ok||!(await r.text()).includes("Virtual Operations Centre"))process.exit(1)}).catch(()=>process.exit(1))'; then
        ready=1
        break
    fi
    sleep 1
done
test "$ready" = 1
printf 'Synthetic /forest smoke passed; not integrated or release approved\n' > qualification/web-openssl-smoke.txt
scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
docker save aranya-web-openssl-diagnostic -o "$work/image.tar"
archive_sha=$(sha256sum "$work/image.tar" | cut -d" " -f1)
docker run --rm -v "$work/image.tar:/image.tar:ro" \
    -v "$RUNNER_TEMP/aranya-trivy-cache:/root/.cache/trivy" \
    "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL \
    --format json --exit-code 1 --timeout 5m > qualification/web-openssl-audit.json
docker run --rm -v "$work/image.tar:/image.tar:ro" \
    -v "$RUNNER_TEMP/aranya-trivy-cache:/root/.cache/trivy" \
    "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-openssl-sbom.cdx.json
read -r candidate user < qualification/web-openssl-image.txt
test "$user" = 65532:65532
test "$(docker image inspect --format '{{.Id}}' aranya-web-openssl-diagnostic)" = "$candidate"
python3 infra/qualification/scan_archive_receipt.py "$work/image.tar" "$archive_sha" "$candidate" "$scanner" "$(git rev-parse HEAD)" qualification/web-openssl-audit.json qualification/web-openssl-sbom.cdx.json qualification/web-scan-archive-receipt.json
echo 'PATCHED_FRONTEND_DIAGNOSTIC_STRICT_SCAN_PASSED'
