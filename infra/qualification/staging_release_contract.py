"""Validate a staging evidence manifest; never deploy or authorize production."""
import re

COMMIT = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
OCI_REF = re.compile(r"^[a-z0-9][a-z0-9./:_-]+@sha256:[0-9a-f]{64}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

REQUIRED_GATES = (
    "publisher_signatures_verified",
    "api_high_critical_scan_zero",
    "web_high_critical_scan_zero",
    "api_sbom_same_archive",
    "web_sbom_same_archive",
    "source_provenance_verified",
    "paired_image_runtime_acceptance",
    "postgres_postgis_migrations",
    "tenant_and_spatial_negative_tests",
    "identity_and_revocation_tests",
    "evidence_integrity_and_access_tests",
    "backup_clean_room_restore",
    "exact_image_browser_smoke",
    "private_network_and_secret_policy",
    "staging_owner_and_security_approval",
)


def validate_manifest(manifest):
    """Return a concise acceptance receipt or raise ValueError on any gap.

    Evidence is declarative input from upstream verifiers; this function checks
    consistency and completeness, not signatures, scans or deployment state.
    """
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    require(isinstance(manifest, dict), "Manifest must be an object")
    require(manifest.get("schema") == "aranya.staging-release.v1", "Unsupported manifest schema")
    commit = manifest.get("source_commit")
    require(isinstance(commit, str) and COMMIT.fullmatch(commit), "Invalid source commit")

    images = manifest.get("images")
    require(isinstance(images, dict), "Missing images")
    for name, runtime, uid, base_prefix in (
        ("api", "python3.11", "10001:10001", "cgr.dev/chainguard/wolfi-base@sha256:"),
        ("web", "node22.23.5", "65532:65532", "gcr.io/distroless/nodejs22-debian13@sha256:"),
    ):
        item = images.get(name)
        require(isinstance(item, dict), "Missing image: " + name)
        ref = item.get("ref")
        require(isinstance(ref, str) and OCI_REF.fullmatch(ref), "Image must use immutable digest: " + name)
        require(item.get("digest") == ref.rsplit("@", 1)[1], "Image reference/digest mismatch: " + name)
        require(item.get("runtime") == runtime and item.get("uid_gid") == uid, "Runtime identity mismatch: " + name)
        base = item.get("base")
        require(isinstance(base, str) and base.startswith(base_prefix) and DIGEST.fullmatch(base.rsplit("@", 1)[-1]),
                "Unpinned or unexpected base: " + name)
        require(item.get("source_commit") == commit, "Image source commit mismatch: " + name)
    require(images["api"]["digest"] != images["web"]["digest"], "API and web image digests must differ")

    evidence = manifest.get("evidence")
    require(isinstance(evidence, dict), "Missing evidence gate results")
    for gate in REQUIRED_GATES:
        receipt = evidence.get(gate)
        require(isinstance(receipt, dict) and receipt.get("passed") is True, "Unpassed gate: " + gate)
        require(receipt.get("source_commit") == commit, "Stale gate source commit: " + gate)
        require(receipt.get("api_digest") == images["api"]["digest"]
                and receipt.get("web_digest") == images["web"]["digest"], "Gate image pair mismatch: " + gate)
        require(isinstance(receipt.get("evidence_sha256"), str)
                and SHA256.fullmatch(receipt["evidence_sha256"]), "Missing evidence checksum: " + gate)

    scope = manifest.get("scope")
    require(isinstance(scope, dict) and scope.get("environment") == "staging"
            and scope.get("synthetic_only") is True and scope.get("external_connectors_enabled") is False,
            "Staging scope must be synthetic and connectors disabled")
    require(scope.get("production_authorized") is False and scope.get("release_authorized") is False
            and scope.get("field_acceptance") is False, "Manifest cannot confer production or field authority")
    return {
        "schema": "aranya.staging-acceptance-receipt.v1",
        "source_commit": commit,
        "api_digest": images["api"]["digest"],
        "web_digest": images["web"]["digest"],
        "gates_passed": len(REQUIRED_GATES),
        "staging_evidence_accepted": True,
        "deployment_performed": False,
        "production_authorized": False,
        "release_authorized": False,
    }
