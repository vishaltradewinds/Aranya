"""Verify exact Wolfi API + signed official Node 22 frontend pair evidence.

This is synthetic qualification evidence only; it never authorizes release.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

SCANNER = "aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
BASE = "cgr.dev/chainguard/wolfi-base@sha256:349d1adbd25aa286f696c7b98fecf82e61949dffb6bc10f408958125ef678464"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0,
            "Missing or unsafe evidence: " + str(path))
    return path.read_bytes()


def document(path):
    return json.loads(read(path))


def verify_image(root, image_file, scan_file, sbom_file, receipt_file, user, commit):
    image, actual_user = read(root / image_file).decode().split()
    require(IMAGE_ID.fullmatch(image) and actual_user == user, "Image identity mismatch: " + image_file)
    scan_path = root / scan_file
    sbom_path = root / sbom_file
    scan = document(scan_path)
    results = scan.get("Results")
    require(isinstance(results, list) and results, "Missing scan results: " + scan_file)
    require(any(r.get("Class") == "os-pkgs" and r.get("Type") in ("wolfi", "chainguard") for r in results),
            "Missing Wolfi OS package scan: " + scan_file)
    require(not any(r.get("Vulnerabilities") for r in results),
            "HIGH/CRITICAL vulnerability gate failed: " + scan_file)
    recorded = scan.get("Metadata", {}).get("ImageID")
    require(recorded is None or recorded == image, "Scanner image identity mismatch: " + scan_file)
    sbom = document(sbom_path)
    require(sbom.get("bomFormat") == "CycloneDX" and sbom.get("components"),
            "Missing CycloneDX SBOM: " + sbom_file)
    receipt = document(root / receipt_file)
    expected = dict(
        contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",
        source_commit=commit,
        image_id=image,
        scanner=SCANNER,
        scan_sha256=hashlib.sha256(read(scan_path)).hexdigest(),
        sbom_sha256=hashlib.sha256(read(sbom_path)).hexdigest(),
        archive_config_verified=True,
        same_archive_scan_and_sbom=True,
        production_authorized=False,
    )
    require(isinstance(receipt, dict) and set(receipt) == set(expected) | {"archive_sha256"},
            "Unexpected scan receipt fields: " + receipt_file)
    require(re.fullmatch(r"[0-9a-f]{64}", receipt["archive_sha256"]) is not None,
            "Invalid archive digest: " + receipt_file)
    require(all(receipt[k] is v if type(v) is bool else receipt[k] == v
                for k, v in expected.items()), "Scan receipt mismatch: " + receipt_file)
    return image


def main(root, commit):
    root = Path(root)
    require(COMMIT.fullmatch(commit) is not None, "Invalid source commit")
    require(read(root / "source-commit.txt").decode().strip() == commit, "API source commit mismatch")
    require(read(root / "base.txt").decode().strip() == BASE, "API base digest mismatch")
    read(root / "wolfi-base-signature-verification.json")

    web_root = root / "paired-web"
    runtime_base = read(web_root / "web-glibc-dynamic-base.txt").decode().strip()
    require(re.fullmatch(r"cgr\.dev/chainguard/glibc-dynamic@sha256:[0-9a-f]{64}", runtime_base) is not None,
            "Frontend base is not immutable Chainguard glibc-dynamic")
    require(runtime_base != BASE, "API and frontend runtime bases must remain distinct")
    for name in ("web-glibc-dynamic-base-signature-verification.json",
                 "web-glibc-dynamic-base-sbom-attestation.json",
                 "web-glibc-dynamic-base-provenance-attestation.json"):
        read(web_root / name)
    base_image_file = read(web_root / "web-glibc-dynamic-base-image.txt").decode().split()
    require(len(base_image_file) == 2 and base_image_file[1] == "base-image",
            "Frontend base image identity marker mismatch")
    base_user = read(web_root / "web-glibc-dynamic-base-user.txt").decode().strip()
    require(base_user not in ("", "0", "0:0", "root"),
            "Frontend base image defaults to root or has no declared runtime user")
    verify_image(web_root, "web-glibc-dynamic-base-image.txt",
                 "web-glibc-dynamic-base-scan.json", "web-glibc-dynamic-base-sbom.cdx.json",
                 "web-glibc-dynamic-base-scan-receipt.json", "base-image", commit)
    release = document(web_root / "web-wolfi-node-release.json")
    require(release.get("version") == "v22.23.5"
            and release.get("npm_version") == "10.9.9"
            and release.get("expected_signed_sha256") == "cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8"
            and release.get("release_keys_commit") == "aa9c60e03ede6da1e133786ee621a6083b3a5e71"
            and release.get("release_keys_commit_verified") is True
            and release.get("archive_sha256") == release.get("expected_signed_sha256")
            and release.get("production_authorized") is False,
            "Official Node release verification evidence mismatch")
    signature_status = read(web_root / "web-wolfi-node-signature-verification.txt").decode()
    require("[GNUPG:] VALIDSIG " in signature_status,
            "Node release PGP signature status is missing")

    api = verify_image(root, "image.txt", "scan.json", "sbom.cdx.json",
                       "scan-archive-receipt.json", "10001:10001", commit)
    web = verify_image(web_root, "web-wolfi-image.txt", "web-wolfi-scan.json",
                       "web-wolfi-sbom.cdx.json", "web-wolfi-scan-receipt.json",
                       "65532:65532", commit)
    require(api != web, "API and frontend must be distinct immutable images")

    api_runtime = document(root / "runtime.json")
    require(api_runtime.get("uid") == 10001 and api_runtime.get("gid") == 10001
            and api_runtime.get("diagnostic_only") is True
            and api_runtime.get("release_authorized") is False,
            "API runtime contract is incomplete or unsafe")
    web_runtime = document(web_root / "web-wolfi-runtime.json")
    require(web_runtime.get("node") == "v22.23.5"
            and web_runtime.get("uid") == 65532 and web_runtime.get("gid") == 65532
            and web_runtime.get("base_digest") == runtime_base
            and web_runtime.get("node_archive_sha256") == release.get("archive_sha256")
            and web_runtime.get("production_authorized") is False,
            "Wolfi frontend runtime contract mismatch")
    require(read(web_root / "web-wolfi-node-modules-build.sha256")
            == read(web_root / "web-wolfi-node-modules-runtime.sha256"),
            "Build/runtime node_modules content mismatch")

    for name in ("native-image.txt", "native-mqtt-image.txt"):
        require(read(root / name).decode().strip() == api, "Native API image mismatch: " + name)
    for name in ("native-ownership.json", "native-forest-identity-schema.json",
                 "native-telemetry.json", "native-tenant-security.json", "native-evidence.json",
                 "native-tls.txt", "native-restricted-read.txt", "native-satellite.json",
                 "native-advisory.json", "native-advisory-write.json", "native-advisory-task.json",
                 "native-incident.txt", "native-lifecycle-read.json", "native-verifier.json",
                 "native-recovery.txt", "native-mqtt.txt"):
        read(root / name)

    for name in ("paired-image-identities.txt", "full-paired-image-identities.txt"):
        require(read(web_root / name).decode().split() == ["api", api, "web", web],
                "Paired image identity mismatch: " + name)
    require(read(web_root / "web-wolfi-node22-browser-image.txt").decode().strip() == web,
            "Browser ran a different frontend image")
    for name in ("web-wolfi-node22-browser.txt", "full-department-browser.txt",
                 "full-gateway-browser.txt", "full-dossier-http.txt", "full-dossier-fixture.txt",
                 "full-department-login-fixture.json", "full-lifecycle-login-fixture.json",
                 "full-lifecycle-read-native.json", "full-commercial-browser.json",
                 "full-commercial-identity-readiness.json", "full-commercial-verifier.txt",
                 "full-commercial-grant-recovery.txt", "full-grant-history-browser.json",
                 "full-grant-governed-browser.json", "full-epoch-read-browser.json",
                 "full-epoch-mutation-fixture-browser.json", "full-epoch-mutation-fixture-server.txt",
                 "full-epoch-mutation-exact-api.jsonl", "full-epoch-mutation-fixture-identities.txt",
                 "full-epoch-mutation-paired-image-identities.txt"):
        read(web_root / name)

    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlink in retained qualification evidence: " + str(path))
        if path.is_file() and path.name not in ("SHA256SUMS", "candidate-manifest.json"):
            hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {
        "schema": "aranya.wolfi-node22-pair-evidence.v1",
        "source_commit": commit,
        "api_image_id": api,
        "web_image_id": web,
        "api_runtime": "Wolfi / Python 3.11 / non-root 10001",
        "frontend_runtime": "Chainguard glibc-dynamic / official Node 22.23.5 / non-root 65532",
        "frontend_base_digest": runtime_base,
        "frontend_node_release_keys_commit": release["release_keys_commit"],
        "frontend_node_archive_sha256": release["archive_sha256"],
        "artifact_evidence_sha256": hashes,
        "qualification_scope": "synthetic_targeted_and_paired",
        "same_archive_scan_and_sbom_qualified": True,
        "paired_chromium_and_departmental_workflows_qualified": True,
        "production_authorized": False,
        "release_authorized": False,
        "default_runtime_security_gate_replaced": False,
    }
    (root / "candidate-manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    print("Exact Wolfi API + official Node 22 frontend evidence verified; synthetic only; no release authorization")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Expected evidence root and source commit")
    main(sys.argv[1], sys.argv[2])
