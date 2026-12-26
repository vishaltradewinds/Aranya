"""Verify an exact Wolfi API + refreshed Distroless frontend pair.

This is disposable synthetic qualification evidence only; it never authorizes release.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

SCANNER = "aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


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


def verify_image(root, image_file, scan_file, sbom_file, receipt_file, user, os_type, commit):
    image, actual_user = read(root / image_file).decode().split()
    require(IMAGE_ID.fullmatch(image) and actual_user == user, "Image identity mismatch: " + image_file)
    scan_path = root / scan_file
    sbom_path = root / sbom_file
    scan = document(scan_path)
    results = scan.get("Results")
    require(isinstance(results, list) and results, "Missing scan results: " + scan_file)
    require(any(r.get("Class") == "os-pkgs" and r.get("Type") == os_type for r in results),
            "Missing expected OS package scan: " + scan_file)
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
    require(re.fullmatch(r"cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}",
                         read(root / "base.txt").decode().strip()) is not None,
            "API base is not immutable Wolfi")
    web_root = root / "paired-web"
    read(root / "wolfi-base-signature-verification.json")
    read(web_root / "web-upstream-signature-verification.json")
    require(re.fullmatch(r"gcr\.io/distroless/nodejs22-debian13@sha256:[0-9a-f]{64}",
                         read(web_root / "web-upstream-base.txt").decode().strip()) is not None,
            "Frontend base is not immutable Distroless Node 22")

    api = verify_image(root, "image.txt", "scan.json", "sbom.cdx.json",
                       "scan-archive-receipt.json", "10001:10001", "wolfi", commit)
    web = verify_image(web_root, "web-upstream-image.txt", "web-upstream-scan.json",
                       "web-upstream-sbom.cdx.json", "web-upstream-scan-receipt.json",
                       "65532:65532", "debian", commit)
    require(api != web, "API and frontend must be distinct immutable images")

    api_runtime = document(root / "runtime.json")
    require(api_runtime.get("uid") == 10001 and api_runtime.get("gid") == 10001
            and api_runtime.get("diagnostic_only") is True
            and api_runtime.get("release_authorized") is False,
            "API runtime contract is incomplete or unsafe")
    web_runtime = document(web_root / "web-upstream-runtime.json")
    require(web_runtime.get("node") == "v22.23.5"
            and web_runtime.get("uid") == 65532 and web_runtime.get("gid") == 65532
            and web_runtime.get("production_authorized") is False,
            "Distroless frontend runtime contract mismatch")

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
    require(read(web_root / "web-upstream-browser-image.txt").decode().strip() == web,
            "Browser ran a different frontend image")
    for name in ("web-upstream-browser.txt", "full-department-browser.txt",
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
        "schema": "aranya.wolfi-distroless-pair-evidence.v1",
        "source_commit": commit,
        "api_image_id": api,
        "web_image_id": web,
        "api_runtime": "Wolfi / Python 3.11 / non-root 10001",
        "frontend_runtime": "Distroless Node 22.23.5 / non-root 65532",
        "artifact_evidence_sha256": hashes,
        "qualification_scope": "synthetic_targeted_and_paired",
        "same_archive_scan_and_sbom_qualified": True,
        "paired_chromium_and_departmental_workflows_qualified": True,
        "production_authorized": False,
        "release_authorized": False,
        "default_runtime_security_gate_replaced": False,
    }
    (root / "candidate-manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    print("Exact Wolfi API + Distroless frontend evidence verified; synthetic only; no release authorization")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Expected evidence root and source commit")
    main(sys.argv[1], sys.argv[2])
