#!/bin/bash
# Synthetic qualification only; no persistent environment or image promotion.
set -euo pipefail
test -n "$RUNNER_TEMP"
test -d qualification
work=$(mktemp -d "$RUNNER_TEMP/aranya-patched-browser.XXXXXX")
cid=''
grant_cid=''
epoch_runtime_cid=''
export ARANYA_LAB_DB_PASSWORD=$(openssl rand -hex 32)
export ARANYA_LAB_JWT_SECRET=$(openssl rand -hex 32)
echo "::add-mask::$ARANYA_LAB_DB_PASSWORD"
echo "::add-mask::$ARANYA_LAB_JWT_SECRET"
api_image=aranya-api-qualification
api_expected=''
# Keep the original Debian contract as default. A Wolfi profile uses
# its own retained scan and receipt paths, never relabelled Debian evidence.
web_profile="${ARANYA_WEB_PROFILE:-debian-openssl}"
api_receipt_dir=wolfi-qualification
web_image=aranya-web-openssl-diagnostic
web_identity_file=qualification/web-openssl-image.txt
web_browser_prefix=qualification/web-openssl
case "$web_profile" in
    debian-openssl) ;;
    wolfi-node24)
        test "${GITHUB_ACTIONS:-false}" = true
        case "${ARANYA_PAIR_WOLFI:-0}" in 1|2) ;; *) exit 1 ;; esac
        api_receipt_dir=wolfi-web/paired-api
        web_image=aranya-web-wolfi-diagnostic
        web_identity_file=wolfi-web/image.txt
        web_browser_prefix=qualification/web-wolfi-node24
        python3 - <<'PY'
import hashlib,json,re,subprocess
from pathlib import Path
commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
scanner="aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
for root,user in ((Path("wolfi-web"),"65532:65532"),(Path("wolfi-web/paired-api"),"10001:10001")):
    image,actual_user=(root/"image.txt").read_text().split()
    assert re.fullmatch(r"sha256:[0-9a-f]{64}",image) and actual_user==user
    scan_path=root/"scan.json"
    sbom_path=root/"sbom.cdx.json"
    receipt=json.loads((root/"scan-archive-receipt.json").read_text())
    expected=dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,
        image_id=image,scanner=scanner,scan_sha256=hashlib.sha256(scan_path.read_bytes()).hexdigest(),
        sbom_sha256=hashlib.sha256(sbom_path.read_bytes()).hexdigest(),
        archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)
    assert set(receipt)==set(expected)|{"archive_sha256"}
    assert re.fullmatch(r"[0-9a-f]{64}",receipt["archive_sha256"])
    assert all(receipt[k] is v if type(v) is bool else receipt[k]==v for k,v in expected.items())
    scan=json.loads(scan_path.read_text())
    assert any(r.get("Class")=="os-pkgs" and r.get("Type") in ("wolfi","chainguard") for r in scan["Results"])
    assert not any(r.get("Vulnerabilities") for r in scan["Results"])
    assert scan.get("Metadata",{}).get("ImageID") in (None,image)
    sbom=json.loads(sbom_path.read_text())
    assert sbom.get("bomFormat")=="CycloneDX" and sbom.get("components")
runtime=json.loads(Path("wolfi-web/runtime.json").read_text())
assert runtime["node"]=="v24.24.0" and runtime["uid"]==runtime["gid"]==65532
assert runtime["production_authorized"] is False
assert runtime["diagnostic_runtime_deviation"] is True
PY
        ;;
    wolfi-node22)
        test "${GITHUB_ACTIONS:-false}" = true
        case "${ARANYA_PAIR_WOLFI:-0}" in 1|2) ;; *) exit 1 ;; esac
        api_receipt_dir=wolfi-qualification
        web_image=aranya-web-wolfi-node22-diagnostic
        web_identity_file=qualification/web-wolfi-image.txt
        web_browser_prefix=qualification/web-wolfi-node22
        python3 - <<'PY'
import hashlib,json,re,subprocess
from pathlib import Path
commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
scanner="aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
api_base=Path("wolfi-qualification/base.txt").read_text().strip()
assert re.fullmatch(r"cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}",api_base)
assert Path("wolfi-qualification/wolfi-base-signature-verification.json").is_file()
runtime_base=Path("qualification/web-glibc-dynamic-base.txt").read_text().strip()
assert re.fullmatch(r"cgr\.dev/chainguard/glibc-dynamic@sha256:[0-9a-f]{64}",runtime_base)
for evidence in ("web-glibc-dynamic-base-signature-verification.json","web-glibc-dynamic-base-sbom-attestation.json","web-glibc-dynamic-base-provenance-attestation.json"):
    assert Path("qualification",evidence).is_file() and Path("qualification",evidence).stat().st_size>0
base_image,base_marker=Path("qualification/web-glibc-dynamic-base-image.txt").read_text().split()
assert re.fullmatch(r"sha256:[0-9a-f]{64}",base_image) and base_marker=="base-image"
assert Path("qualification/web-glibc-dynamic-base-user.txt").is_file()
base_scan_path=Path("qualification/web-glibc-dynamic-base-scan.json")
base_sbom_path=Path("qualification/web-glibc-dynamic-base-sbom.cdx.json")
base_scan=json.loads(base_scan_path.read_text())
assert any(r.get("Class")=="os-pkgs" and r.get("Type") in ("wolfi","chainguard") for r in base_scan["Results"])
assert not any(r.get("Vulnerabilities") for r in base_scan["Results"])
base_sbom=json.loads(base_sbom_path.read_text())
assert base_sbom.get("bomFormat")=="CycloneDX" and base_sbom.get("components")
base_receipt=json.loads(Path("qualification/web-glibc-dynamic-base-scan-receipt.json").read_text())
base_expected=dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,image_id=base_image,scanner=scanner,
    scan_sha256=hashlib.sha256(base_scan_path.read_bytes()).hexdigest(),sbom_sha256=hashlib.sha256(base_sbom_path.read_bytes()).hexdigest(),
    archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)
assert set(base_receipt)==set(base_expected)|{"archive_sha256"}
assert all(base_receipt[k] is v if type(v) is bool else base_receipt[k]==v for k,v in base_expected.items())
items=(
    (Path("wolfi-qualification"),"image.txt","scan.json","sbom.cdx.json","scan-archive-receipt.json","10001:10001"),
    (Path("qualification"),"web-wolfi-image.txt","web-wolfi-scan.json","web-wolfi-sbom.cdx.json","web-wolfi-scan-receipt.json","65532:65532"),
)
for root,image_name,scan_name,sbom_name,receipt_name,user in items:
    image,actual_user=(root/image_name).read_text().split()
    assert re.fullmatch(r"sha256:[0-9a-f]{64}",image) and actual_user==user
    scan_path=root/scan_name
    sbom_path=root/sbom_name
    receipt=json.loads((root/receipt_name).read_text())
    expected=dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,
        image_id=image,scanner=scanner,scan_sha256=hashlib.sha256(scan_path.read_bytes()).hexdigest(),
        sbom_sha256=hashlib.sha256(sbom_path.read_bytes()).hexdigest(),
        archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)
    assert set(receipt)==set(expected)|{"archive_sha256"}
    assert re.fullmatch(r"[0-9a-f]{64}",receipt["archive_sha256"])
    assert all(receipt[k] is v if type(v) is bool else receipt[k]==v for k,v in expected.items())
    scan=json.loads(scan_path.read_text())
    assert any(r.get("Class")=="os-pkgs" and r.get("Type")=="wolfi" for r in scan["Results"])
    assert not any(r.get("Vulnerabilities") for r in scan["Results"])
    assert scan.get("Metadata",{}).get("ImageID") in (None,image)
    sbom=json.loads(sbom_path.read_text())
    assert sbom.get("bomFormat")=="CycloneDX" and sbom.get("components")
release=json.loads(Path("qualification/web-wolfi-node-release.json").read_text())
assert release["version"]=="v22.23.5" and release["npm_version"]=="10.9.9"
assert release["release_keys_commit"]=="aa9c60e03ede6da1e133786ee621a6083b3a5e71"
assert release["expected_signed_sha256"]=="cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8"
assert release["archive_sha256"]==release["expected_signed_sha256"]
assert release["release_keys_commit_verified"] is True
assert release["signature_status_file"]=="web-wolfi-node-signature-verification.txt"
status=Path("qualification/web-wolfi-node-signature-verification.txt").read_text()
assert "[GNUPG:] VALIDSIG " in status
commit=json.loads(Path("qualification/web-wolfi-release-keys-commit.json").read_text())
assert commit["sha"]==release["release_keys_commit"] and commit["commit"]["verification"]["verified"] is True
assert release["production_authorized"] is False
assert Path("qualification/web-glibc-dynamic-base.txt").read_text().strip()==runtime_base
runtime=json.loads(Path("qualification/web-wolfi-runtime.json").read_text())
assert runtime["node"]=="v22.23.5" and runtime["uid"]==runtime["gid"]==65532
assert runtime["base_digest"]==runtime_base
assert runtime["node_archive_sha256"]==release["archive_sha256"]
assert runtime["production_authorized"] is False
assert Path("qualification/web-wolfi-node-modules-build.sha256").read_bytes()==Path("qualification/web-wolfi-node-modules-runtime.sha256").read_bytes()
PY
        ;;
    distroless-node22)
        test "${GITHUB_ACTIONS:-false}" = true
        case "${ARANYA_PAIR_WOLFI:-0}" in 1|2) ;; *) exit 1 ;; esac
        api_receipt_dir=wolfi-qualification
        web_image=aranya-web-upstream-diagnostic
        web_identity_file=qualification/web-upstream-image.txt
        web_browser_prefix=qualification/web-upstream
        python3 - <<'PY'
import hashlib,json,re,subprocess
from pathlib import Path
commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
scanner="aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
items=(
    (Path("wolfi-qualification"),"image.txt","scan.json","sbom.cdx.json","scan-archive-receipt.json","10001:10001","wolfi"),
    (Path("qualification"),"web-upstream-image.txt","web-upstream-scan.json","web-upstream-sbom.cdx.json","web-upstream-scan-receipt.json","65532:65532","debian"),
)
for root,image_name,scan_name,sbom_name,receipt_name,user,os_type in items:
    image,actual_user=(root/image_name).read_text().split()
    assert re.fullmatch(r"sha256:[0-9a-f]{64}",image) and actual_user==user
    scan_path=root/scan_name
    sbom_path=root/sbom_name
    receipt=json.loads((root/receipt_name).read_text())
    expected=dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,
        image_id=image,scanner=scanner,scan_sha256=hashlib.sha256(scan_path.read_bytes()).hexdigest(),
        sbom_sha256=hashlib.sha256(sbom_path.read_bytes()).hexdigest(),
        archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)
    assert set(receipt)==set(expected)|{"archive_sha256"}
    assert re.fullmatch(r"[0-9a-f]{64}",receipt["archive_sha256"])
    assert all(receipt[k] is v if type(v) is bool else receipt[k]==v for k,v in expected.items())
    scan=json.loads(scan_path.read_text())
    assert any(r.get("Class")=="os-pkgs" and r.get("Type")==os_type for r in scan["Results"])
    assert not any(r.get("Vulnerabilities") for r in scan["Results"])
    assert scan.get("Metadata",{}).get("ImageID") in (None,image)
    sbom=json.loads(sbom_path.read_text())
    assert sbom.get("bomFormat")=="CycloneDX" and sbom.get("components")
runtime=json.loads(Path("qualification/web-upstream-runtime.json").read_text())
assert runtime["node"]=="v22.23.5" and runtime["uid"]==runtime["gid"]==65532
assert runtime["production_authorized"] is False
PY
        ;;
    *) echo "Unsupported frontend evidence profile" >&2; exit 1 ;;
esac
case "${ARANYA_PAIR_WOLFI:-0}" in
    0) ;;
    1|2)
        test "${GITHUB_ACTIONS:-false}" = true
        read -r api_expected api_user < "$api_receipt_dir/image.txt"
        test "$api_user" = 10001:10001
        api_image=aranya-api-wolfi-diagnostic
        test "$(docker image inspect --format '{{.Id}}' "$api_image")" = "$api_expected"
        if [ "$ARANYA_PAIR_WOLFI" = 2 ]; then
            export COMPOSE_PROJECT_NAME=aranya-ci-lab
        else
            export COMPOSE_PROJECT_NAME=aranya-wolfi-pair-ci
        fi
        ;;
    *) exit 1 ;;
esac
compose=(docker compose -f compose.lab.yml -f "$work/override.yml")
cleanup() {
    rc=$?
    trap - EXIT
    if [ -n "$grant_cid" ]; then
        docker stop -t 15 "$grant_cid" >/dev/null 2>&1 || rc=1
        docker rm -f "$grant_cid" >/dev/null 2>&1 || rc=1
    fi
    if [ -n "$epoch_runtime_cid" ]; then docker rm -f "$epoch_runtime_cid" >/dev/null 2>&1 || rc=1; fi
    if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || rc=1; fi
    "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || rc=1
    rm -rf "$work"
    exit "$rc"
}
trap cleanup EXIT
cat > "$work/override.yml" <<YAML
services:
  api:
    image: $api_image
    pull_policy: never
  migrate:
    image: $api_image
    pull_policy: never
YAML
if [ -n "$api_expected" ]; then
    cat > "$work/override.yml" <<YAML
services:
  api:
    image: $api_image
    pull_policy: never
    read_only: true
    tmpfs:
      - /tmp:rw,nosuid,nodev,size=64m
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
  migrate:
    image: $api_image
    pull_policy: never
    read_only: true
    tmpfs:
      - /tmp:rw,nosuid,nodev,size=64m
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
YAML
fi
# Match the ID and user recorded by the completed strict diagnostic scan.
read -r candidate user < "$web_identity_file"
test "$user" = 65532:65532
test "$(docker image inspect --format '{{.Id}}' "$web_image")" = "$candidate"
test "$(docker image inspect --format '{{.Id}}' "$candidate")" = "$candidate"
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait --wait-timeout 120 db
"${compose[@]}" run --rm --no-deps migrate
"${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 120 api
api_cid=$("${compose[@]}" ps -q api)
test -n "$api_cid"
if [ -n "$api_expected" ]; then
    test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
    test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$api_cid")" = true
fi
"${compose[@]}" exec -T api python -m app.lab_demo
if [ "${ARANYA_PAIR_WOLFI:-0}" = 2 ]; then
    # The candidate API remains unmodified. TestClient-only dependencies
    # and fixture creation run in a separate disposable test image.
    docker build -f infra/qualification/Dockerfile.fixture --target testclient -t aranya-paired-testclient-fixture .
    export DATABASE_URL="postgresql+psycopg://aranya_lab:$ARANYA_LAB_DB_PASSWORD@db:5432/aranya_lab"
    export ARANYA_JWT_SECRET="$ARANYA_LAB_JWT_SECRET"
    echo "::add-mask::$DATABASE_URL"
    fixture_probe() {
        docker run --rm --network "${COMPOSE_PROJECT_NAME}_default" --read-only \
            --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
            -e DATABASE_URL -e ARANYA_JWT_SECRET -e ARANYA_ENV=test \
            -e ARANYA_SIMULATION=true -e ARANYA_INTEGRATED_LAB=true -e ARANYA_ALLOW_CREATE_ALL=false \
            --entrypoint python aranya-paired-testclient-fixture -m "$1"
    }
    departmental_fixture_id=$(docker image inspect --format '{{.Id}}' aranya-paired-testclient-fixture)
    test "$departmental_fixture_id" != "$api_expected"
    test "$departmental_fixture_id" != "$candidate"
    test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c 'SELECT count(*) FROM virtual_signed_events')" = 6
    fixture_probe app.db_login_probe | tee qualification/full-department-login-fixture.json
    for probe in fsi_acceptance advisory_native_probe advisory_write_probe advisory_task_native_probe incident_native_probe; do
        "${compose[@]}" exec -T api python -m "app.$probe" | tee "qualification/full-$probe.txt"
    done
    "${compose[@]}" exec -T api python -m app.lifecycle_read_probe | tee qualification/full-lifecycle-read-native.json
    fixture_probe app.lifecycle_login_probe | tee qualification/full-lifecycle-login-fixture.json
    test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_read_a','aranya_read_b','aranya_lifecycle_direct')")" = 0
    printf 'fixture %s\napi %s\n' "$departmental_fixture_id" "$api_expected" > qualification/full-department-login-fixture-identities.txt
    fixture_probe app.restricted_runtime_probe | tee qualification/full-dossier-fixture.txt
    test "$(docker image inspect --format '{{.Id}}' aranya-api-candidate)" = "$api_expected"
    bash infra/qualification/reduced_dossier.sh | tee qualification/full-dossier-http.txt
fi
# Loopback exposure, no access to the lab DB network; browser uses the
# already qualified loopback API URL embedded in the built application.
cid=$(docker run -d --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:3000:3000 "$candidate")
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
ready=0
for i in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:3000/forest -o /dev/null; then ready=1; break; fi
    sleep 1
done
test "$ready" = 1
python -m venv "$work/browser"
"$work/browser/bin/python" -m pip install playwright==1.51.0
"$work/browser/bin/python" -m playwright install --with-deps chromium
if [ "${ARANYA_PAIR_WOLFI:-0}" = 2 ]; then
    "$work/browser/bin/python" frontend/tests/forest_browser.py | tee qualification/full-department-browser.txt
    # Preserve the existing lab ordering; restricted probes requiring httpx
    # remain explicitly separate fixture/TestClient evidence, not image parity.
    for probe in restricted_numeric_probe restricted_observation_probe gateway_native_probe gateway_write_probe; do
        fixture_probe "app.$probe" | tee "qualification/full-fixture-$probe.txt"
    done
    "$work/browser/bin/python" frontend/tests/gateway_browser.py | tee qualification/full-gateway-browser.txt
    fixture_probe app.gateway_workspace_probe | tee qualification/full-fixture-gateway_workspace_probe.txt
else
    "$work/browser/bin/python" frontend/tests/patched_candidate_browser.py | tee "$web_browser_prefix-browser.txt"
    printf '%s\n' "$candidate" > "$web_browser_prefix-browser-image.txt"
fi
if [ -n "$api_expected" ]; then
    test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
    test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
    if [ "$ARANYA_PAIR_WOLFI" = 2 ]; then
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/full-paired-image-identities.txt
        echo 'WOLFI_FULL_DEPARTMENT_GATEWAY_DOSSIER_ACCEPTANCE_PASSED (synthetic; separate TestClient fixture)'
        # Reuse the exact scanned API and web artifacts for real grant service
        # HTTP and Chromium; no pip installation or image rebuild.
        "${compose[@]}" run --rm --no-deps api python -c 'import importlib.util; assert importlib.util.find_spec("httpx") is None; import app.commercial_review_grant_interlock_lab; import app.commercial_review_grant_browser_lab'
        "${compose[@]}" stop api
        for mode in read governed; do
            args=()
            test "$mode" = read || args=(--governed)
            "${compose[@]}" run -d --no-deps --service-ports --name aranya-reviewer-grant-browser api python -m app.commercial_review_grant_browser_lab "${args[@]}"
            grant_cid=aranya-reviewer-grant-browser
            test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
            test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$grant_cid")" = true
            ready=0
            for i in $(seq 1 60); do
                if [ "$(docker inspect --format '{{.State.Running}}' "$grant_cid")" != true ]; then
                    docker logs --tail 100 "$grant_cid" >&2 || true
                    exit 1
                fi
                if curl -fsS http://127.0.0.1:8000/health/ready >/dev/null; then ready=1; break; fi
                sleep 2
            done
            test "$ready" = 1
            if [ "$mode" = read ]; then
                "$work/browser/bin/python" frontend/tests/reviewer_grant_live_browser.py | tee qualification/full-grant-history-browser.json
            else
                "$work/browser/bin/python" frontend/tests/reviewer_grant_governed_browser.py | tee qualification/full-grant-governed-browser.json
            fi
            test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
            test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
            docker stop -t 15 "$grant_cid" >/dev/null
            # Uvicorn may re-raise SIGTERM after its graceful finally block.
            # Reject forced termination and verify database/role cleanup below.
            exit_code=$(docker inspect --format '{{.State.ExitCode}}' "$grant_cid")
            case "$exit_code" in 0|143) ;; *) exit 1 ;; esac
            docker rm "$grant_cid" >/dev/null
            grant_cid=''
            test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_database WHERE datname='aranya_canonical_identity_fixture'")" = 0
            test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_grant_admin_http','aranya_grant_probe_review','aranya_grant_probe_exec','aranya_grant_probe_owner','aranya_canonical_identity_exec','aranya_canonical_identity_owner')")" = 0
        done
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/full-grant-paired-image-identities.txt
        echo 'WOLFI_POPULATED_HISTORY_GOVERNED_GRANT_BROWSER_ACCEPTANCE_PASSED (synthetic; no release authority)'
        # Independent identity fixtures run on the same scanned pair.
        # Neither installs test-only dependencies into the API image.
        "${compose[@]}" run --rm --no-deps api python -c 'import importlib.util; assert importlib.util.find_spec("httpx") is None; import app.commercial_identity_browser_lab; import app.commercial_identity_governed_browser_lab'
        for mode in identity-read identity-governed; do
            case "$mode" in
                identity-read)
                    fixture=aranya-identity-browser
                    module=app.commercial_identity_browser_lab
                    browser_test=identity_admin_live_browser.py
                    ;;
                identity-governed)
                    fixture=aranya-governed-admin-browser
                    module=app.commercial_identity_governed_browser_lab
                    browser_test=identity_governed_live_browser.py
                    ;;
            esac
            "${compose[@]}" run -d --no-deps --service-ports --name "$fixture" api python -m "$module"
            grant_cid="$fixture"
            test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
            test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$grant_cid")" = true
            ready=0
            for i in $(seq 1 60); do
                if [ "$(docker inspect --format '{{.State.Running}}' "$grant_cid")" != true ]; then
                    docker logs --tail 100 "$grant_cid" >&2 || true
                    exit 1
                fi
                if curl -fsS http://127.0.0.1:8000/health/ready >/dev/null; then ready=1; break; fi
                sleep 2
            done
            test "$ready" = 1
            "$work/browser/bin/python" "frontend/tests/$browser_test" | tee "qualification/full-$mode-browser.json"
            test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
            test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
            docker stop -t 15 "$grant_cid" >/dev/null
            exit_code=$(docker inspect --format '{{.State.ExitCode}}' "$grant_cid")
            case "$exit_code" in 0|143) ;; *) exit 1 ;; esac
            docker rm "$grant_cid" >/dev/null
            grant_cid=''
            test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_database WHERE datname IN ('aranya_identity_browser_fixture','aranya_canonical_identity_fixture')")" = 0
            test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_identity_browser_reader','aranya_canonical_identity_owner','aranya_canonical_identity_exec','aranya_canonical_identity_http','aranya_credential_exchange_lab','aranya_governed_browser_session_reader')")" = 0
        done
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/full-identity-paired-image-identities.txt
        echo 'WOLFI_IDENTITY_AND_PROVIDER_BROWSER_ACCEPTANCE_PASSED (synthetic; no release authority)'
        # Preserve departmental isolation: the commercial native baseline
        # starts on a newly migrated disposable database, not retained RLS.
        "${compose[@]}" down -v --remove-orphans
        "${compose[@]}" up -d --wait --wait-timeout 120 db
        "${compose[@]}" run --rm --no-deps migrate
        "${compose[@]}" run --rm --no-deps migrate
        test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c 'SELECT version_num FROM alembic_version')" = 0033_forest_identity_consent
        "${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 120 api
        api_cid=$("${compose[@]}" ps -q api)
        test -n "$api_cid"
        test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
        test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$api_cid")" = true
        commercial_fixture_probe() {
            # The test client and secondary fixture HTTP servers run outside
            # the scanned artifact; use its network namespace for loopback.
            docker run --rm --network "container:$api_cid" --read-only \
                --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
                -e DATABASE_URL -e ARANYA_JWT_SECRET -e ARANYA_ENV=test \
                -e ARANYA_SIMULATION=true -e ARANYA_INTEGRATED_LAB=true -e ARANYA_ALLOW_CREATE_ALL=false \
                --entrypoint python aranya-paired-testclient-fixture -m "app.$1"
        }
        for probe in commercial_native_probe commercial_read_login_probe commercial_reviewer_login_probe \
                     commercial_handover_native_probe commercial_write_probe commercial_mediated_api_probe \
                     commercial_review_write_probe commercial_mediated_review_probe commercial_handover_write_probe \
                     commercial_mediated_handover_probe; do
            commercial_fixture_probe "$probe" | tee "qualification/commercial-fixture-$probe.txt"
        done
        # The integrity verifier runs in its own networkless container
        # derived from the exact candidate image, with no DB credentials.
        test "$(docker image inspect --format '{{.Id}}' "$("${compose[@]}" images -q api)")" = "$api_expected"
        field_fixture=$(docker image inspect --format '{{.Id}}' aranya-paired-testclient-fixture)
        ARANYA_COMMERCIAL_FIELD_FIXTURE_IMAGE="$field_fixture" python3 infra/qualification/commercial_verifier.py | tee qualification/full-commercial-verifier.txt
        for probe in commercial_challenge_probe commercial_source_event_probe commercial_source_authority_probe \
                     commercial_source_attested_probe commercial_source_governance_probe; do
            commercial_fixture_probe "$probe" | tee "qualification/commercial-fixture-$probe.txt"
        done
        "$work/browser/bin/python" frontend/tests/economy_browser.py | tee qualification/full-commercial-browser.json
        "${compose[@]}" exec -T api python -m app.commercial_identity_readiness | tee qualification/full-commercial-identity-readiness.json
        for probe in commercial_identity_native_probe commercial_identity_canonical_probe; do
            commercial_fixture_probe "$probe" | tee "qualification/commercial-fixture-$probe.txt"
        done
        "${compose[@]}" exec -T db sh -s < infra/postgres/reviewer_grant_recovery_acceptance.sh | tee qualification/full-commercial-grant-recovery.txt
        commercial_fixture_probe commercial_epoch_application_probe | tee qualification/commercial-fixture-commercial_epoch_application_probe.txt
        test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
        test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
        "${compose[@]}" stop api
        "${compose[@]}" run -d --no-deps --service-ports --name aranya-epoch-browser api python -m app.commercial_epoch_browser_lab
        grant_cid=aranya-epoch-browser
        test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
        test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$grant_cid")" = true
        ready=0
        for i in $(seq 1 60); do
            if [ "$(docker inspect --format '{{.State.Running}}' "$grant_cid")" != true ]; then
                docker logs --tail 100 "$grant_cid" >&2 || true
                exit 1
            fi
            if curl -fsS http://127.0.0.1:8000/health/ready >/dev/null; then ready=1; break; fi
            sleep 2
        done
        test "$ready" = 1
        "$work/browser/bin/python" frontend/tests/epoch_dashboard_live_browser.py | tee qualification/full-epoch-read-browser.json
        test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$api_expected"
        test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
        docker stop -t 15 "$grant_cid" >/dev/null
        exit_code=$(docker inspect --format '{{.State.ExitCode}}' "$grant_cid")
        case "$exit_code" in 0|143) ;; *) exit 1 ;; esac
        docker rm "$grant_cid" >/dev/null
        grant_cid=''
        test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM commercial_identity_epochs WHERE user_id IN ('commercial-native-owner','commercial-native-foreign')")" = 0
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/full-commercial-paired-image-identities.txt
        echo 'WOLFI_COMMERCIAL_AND_EPOCH_READ_BROWSER_ACCEPTANCE_PASSED (synthetic; separate test fixtures; no release authority)'
        # Keep TestClient setup and rollback tests in the external fixture.
        # All real browser-facing API processes run inside the scanned image.
        # Shared private control contains synthetic profile parameters only.
        fixture_id=$(docker image inspect --format '{{.Id}}' aranya-paired-testclient-fixture)
        test "$fixture_id" != "$api_expected"
        test "$fixture_id" != "$candidate"
        control="$work/epoch-control"
        mkdir -m 700 "$control"
        sudo chown 10001:10001 "$control"
        epoch_runtime_cid=aranya-exact-epoch-runtime
        docker run -d --name "$epoch_runtime_cid" --network "${COMPOSE_PROJECT_NAME}_default" --read-only \
            --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
            --mount "type=bind,src=$control,dst=/qualification-control" \
            -p 127.0.0.1:8000:8000 -e DATABASE_URL -e ARANYA_JWT_SECRET -e ARANYA_ENV=test \
            -e ARANYA_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000 \
            -e ARANYA_SIMULATION=true -e ARANYA_INTEGRATED_LAB=true -e ARANYA_ALLOW_CREATE_ALL=false \
            --entrypoint python "$api_expected" -m app.commercial_epoch_runtime_bridge
        test "$(docker inspect --format '{{.Image}}' "$epoch_runtime_cid")" = "$api_expected"
        test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$epoch_runtime_cid")" = true
        for i in $(seq 1 60); do
            test "$(docker inspect --format '{{.State.Running}}' "$epoch_runtime_cid")" = true
            if docker exec "$epoch_runtime_cid" python -c 'from pathlib import Path; assert Path("/qualification-control/bridge-ready.json").is_file()'; then break; fi
            sleep 1
        done
        docker exec "$epoch_runtime_cid" python -c 'from pathlib import Path; Path("/qualification-control/bridge-ready.json").unlink()'
        grant_cid=aranya-epoch-mutation-probe
        docker run -d --name "$grant_cid" --network "container:$epoch_runtime_cid" --read-only \
            --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
            --mount "type=bind,src=$control,dst=/qualification-control" -e ARANYA_EPOCH_RUNTIME_BRIDGE=1 \
            -e DATABASE_URL -e ARANYA_JWT_SECRET -e ARANYA_ENV=test \
            -e ARANYA_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000 \
            -e ARANYA_SIMULATION=true -e ARANYA_INTEGRATED_LAB=true -e ARANYA_ALLOW_CREATE_ALL=false \
            --entrypoint python "$fixture_id" -m app.commercial_epoch_mutation_browser_lab
        test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$fixture_id"
        test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$grant_cid")" = true
        "$work/browser/bin/python" frontend/tests/epoch_mutation_live_browser.py | tee qualification/full-epoch-mutation-fixture-browser.json
        exit_code=$(timeout 360 docker wait "$grant_cid")
        test "$exit_code" = 0
        docker logs "$grant_cid" > qualification/full-epoch-mutation-fixture-server.txt 2>&1
        test "$(timeout 45 docker wait "$epoch_runtime_cid")" = 0
        docker logs "$epoch_runtime_cid" > qualification/full-epoch-mutation-exact-api.jsonl 2>&1
        test "$(docker inspect --format '{{.Image}}' "$epoch_runtime_cid")" = "$api_expected"
        docker rm "$epoch_runtime_cid" >/dev/null
        epoch_runtime_cid=''
        sudo test -z "$(sudo ls -A "$control")"
        sudo rmdir "$control"
        test "$(docker inspect --format '{{.Image}}' "$grant_cid")" = "$fixture_id"
        test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
        docker rm "$grant_cid" >/dev/null
        grant_cid=''
        test "$("${compose[@]}" exec -T db psql -X -qAt -U aranya_lab -d aranya_lab -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM commercial_identity_epochs WHERE user_id IN ('commercial-native-owner','commercial-native-foreign','commercial-native-reviewer','commercial-native-receiver')")" = 0
        printf 'fixture %s\nweb %s\n' "$fixture_id" "$candidate" > qualification/full-epoch-mutation-fixture-identities.txt
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/full-epoch-mutation-paired-image-identities.txt
        echo 'WOLFI_EXACT_PAIRED_EPOCH_MUTATION_ACCEPTANCE_PASSED (separate orchestration fixture; no release authority)'
    else
        printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/paired-image-identities.txt
        printf 'WOLFI_PAIRED_BROWSER_ACCEPTANCE_PASSED profile=%s (synthetic; no release authority)\n' "$web_profile"
    fi
fi
