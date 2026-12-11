"""Verify retained qualification evidence; never authorize production release."""
import hashlib
import json
import re
import sys
from pathlib import Path
from scan_archive_receipt import SCANNER

ID = re.compile(r"sha256:[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")

def require(condition, message):
    if not condition:
        raise ValueError(message)

# Historical manifests must remain reproducible; fresh qualification is stricter.
REVIEWED_NODE24_VERSIONS = ("v24.22.3", "v24.24.0")
CURRENT_NODE24_VERSION = "v24.24.0"

def verify(root, commit, api, web, profile="debian-openssl", *, fresh=False):
    root = Path(root)
    require(SHA.fullmatch(commit) and ID.fullmatch(api) and ID.fullmatch(web) and api != web,
            "Invalid source or image identity")
    require(profile in ("debian-openssl","wolfi-node24"), "Unknown evidence profile")
    wolfi = profile == "wolfi-node24"
    # Resolve explicit evidence paths, never copy or relabel Wolfi as Debian.
    def location(name):
        if not wolfi:
            return root / name
        web_paths = {
            "paired-web/web-openssl-image.txt": "image.txt",
            "paired-web/web-openssl-audit.json": "scan.json",
            "paired-web/web-openssl-sbom.cdx.json": "sbom.cdx.json",
            "paired-web/web-scan-archive-receipt.json": "scan-archive-receipt.json",
            "paired-web/web-openssl-browser.txt": "paired-browser/web-wolfi-node24-browser.txt",
            "paired-web/web-openssl-browser-image.txt": "paired-browser/web-wolfi-node24-browser-image.txt",
        }
        if name in web_paths:
            return root / web_paths[name]
        if name.startswith("paired-web/"):
            return root / "paired-browser" / name.removeprefix("paired-web/")
        return root / "paired-api" / name
    def read(name):
        p = location(name)
        require(p.is_file() and not p.is_symlink() and p.stat().st_size > 0, "Missing evidence: "+name)
        return p.read_text()
    def document(name):
        return json.loads(read(name))
    if wolfi:
        # Retain the same API source, scan, native and MQTT requirements.
        require((root/"source-commit.txt").read_text().strip()==commit,"Web source commit mismatch")
        require((root/"base.txt").read_text().strip()==read("base.txt").strip(),"Pair base mismatch")
        runtime=json.loads((root/"runtime.json").read_text())
        require(runtime.get("node") in ((CURRENT_NODE24_VERSION,) if fresh else REVIEWED_NODE24_VERSIONS) and runtime.get("uid")==runtime.get("gid")==65532
                and runtime.get("diagnostic_runtime_deviation") is True
                and runtime.get("production_authorized") is False,"Unexpected frontend runtime")
        require((root/"governed-pair-identities.txt").read_text().split()==["api",api,"web",web],"Governed pair mismatch")
        browser=json.loads((root/"governed-browser.json").read_text())
        require(type(browser.get("forest_governed_live_browser_checks")) is int
                and browser["forest_governed_live_browser_checks"]>=18
                and all(browser.get(k) is False for k in ("intercepted_api","browser_execution_authorized","production_authorized")),
                "Unsafe governed browser evidence")
        recording=json.loads((root/"paired-api/governed-recording.json").read_text())
        execution=recording.get("restricted_execution",{})
        require(recording.get("browser_recording_verified") is True and recording.get("production_authorized") is False
                and all(execution.get(k) is True for k in ("actual_restricted_executor_login","execution_digest_parity","execution_rollback_verified","restricted_reactivation"))
                and type(execution.get("restricted_execution_denials")) is int and execution["restricted_execution_denials"]>=31
                and all(type(execution.get(k)) is int and execution[k]>=1 for k in ("concurrent_capability_denials","observed_executor_lock_waits","restricted_transaction_races"))
                and all(execution.get(k) is False for k in ("production_authorized","restricted_enrollment","restricted_revocation")),
                "Incomplete restricted recording evidence")
    require(read("source-commit.txt").strip() == commit, "Source commit mismatch")
    require(re.fullmatch(r"cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}",read("base.txt").strip()),"Unpinned base")
    require(read("image.txt").split() == [api,"10001:10001"],"API identity mismatch")
    require(read("paired-web/web-openssl-image.txt").split() == [web,"65532:65532"],"Web identity mismatch")
    for name in ("native-image.txt","native-mqtt-image.txt"):
        require(read(name).strip()==api,"Native image mismatch: "+name)
    require(read("paired-web/web-openssl-browser-image.txt").strip()==web,"Browser image mismatch")
    for name in ("paired-web/paired-image-identities.txt","paired-web/full-paired-image-identities.txt","paired-web/full-grant-paired-image-identities.txt","paired-web/full-identity-paired-image-identities.txt","paired-web/full-commercial-paired-image-identities.txt"):
        require(read(name).split()==["api",api,"web",web],"Paired image mismatch: "+name)
    for name,os_type,image in (("scan.json","wolfi",api),("paired-web/web-openssl-audit.json","wolfi" if wolfi else "debian",web)):
        scan=document(name)
        results=scan.get("Results",[])
        require(any(r.get("Class")=="os-pkgs" and r.get("Type")==os_type for r in results),"Missing OS scan: "+name)
        require(not any(r.get("Vulnerabilities") for r in results),"Vulnerability gate failed: "+name)
        # Trivy may report an image ID for a docker archive. If present it
        # must agree; the workflow also verifies the exact scanned image tag.
        recorded=scan.get("Metadata",{}).get("ImageID")
        require(recorded is None or recorded==image,"Scanner image mismatch: "+name)
    for receipt_name,scan_name,sbom_name,image in (
            ("scan-archive-receipt.json","scan.json","sbom.cdx.json",api),
            ("paired-web/web-scan-archive-receipt.json","paired-web/web-openssl-audit.json",
             "paired-web/web-openssl-sbom.cdx.json",web)):
        receipt=document(receipt_name)
        expected=dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,image_id=image,
            scanner=SCANNER,scan_sha256=hashlib.sha256(location(scan_name).read_bytes()).hexdigest(),
            sbom_sha256=hashlib.sha256(location(sbom_name).read_bytes()).hexdigest(),
            archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)
        require(isinstance(receipt,dict) and set(receipt)==set(expected)|{"archive_sha256"}
                and isinstance(receipt["archive_sha256"],str) and re.fullmatch(r"[0-9a-f]{64}",receipt["archive_sha256"])
                and all(receipt[k] is v if type(v) is bool else receipt[k]==v for k,v in expected.items()),
                "Scan archive provenance mismatch: "+receipt_name)
    for name in ("sbom.cdx.json","paired-web/web-openssl-sbom.cdx.json"):
        sbom=document(name)
        require(sbom.get("bomFormat")=="CycloneDX" and sbom.get("components"),"Missing SBOM: "+name)
    for name in ("native-ownership.json","native-tenant-security.json","native-evidence.json",
                 "native-tls.txt","native-recovery.txt","native-mqtt.txt","paired-web/web-openssl-browser.txt",
                 "paired-web/full-department-browser.txt","paired-web/full-gateway-browser.txt",
                 "paired-web/full-dossier-http.txt","paired-web/full-dossier-fixture.txt"):
        read(name)
    forest_lines=[line.removeprefix("FOREST_CONSOLIDATION_ACCEPTANCE ") for line in
                  read("paired-web/full-department-browser.txt").splitlines()
                  if line.startswith("FOREST_CONSOLIDATION_ACCEPTANCE ")]
    require(len(forest_lines)==1,"Missing or duplicate consolidated forest browser receipt")
    forest=json.loads(forest_lines[0])
    required_forest={"contract":"ARANYA-FOREST-CONSOLIDATION-BROWSER/1","preparedness_reference_and_revocation":True,"ecology_complete_and_incomplete":True,"session_draft_network_retry":True,"encrypted_backup_reload_and_restore":True,"wrong_passphrase_rejected":True,"tampered_ciphertext_rejected":True,"acknowledged_draft_idempotent_replay":True,"session_cleanup":True,"synthetic":True,"production_authorized":False,"network_fault_injection":True,"offline_login_qualified":False}
    require(isinstance(forest,dict) and set(forest)==set(required_forest)
            and all(forest[k] is v if type(v) is bool else forest[k]==v
                    for k,v in required_forest.items()),"Incomplete or unsafe consolidated forest browser evidence")
    departmental=document("paired-web/full-department-login-fixture.json")
    lifecycle=document("paired-web/full-lifecycle-login-fixture.json")
    for report,key,minimum in ((departmental,"restricted_login_sql_checks",38),
                               (departmental,"restricted_router_checks",56),(departmental,"department_profile_denials",4),
                               (lifecycle,"lifecycle_direct_login_checks",40)):
        require(type(report.get(key)) is int and report[key]>=minimum,"Insufficient departmental fixture checks: "+key)
    require(departmental.get("live_api_role_changed") is False and departmental.get("synthetic") is True
            and lifecycle.get("network_http_verified") is False and lifecycle.get("production_rls_installed") is False
            and lifecycle.get("lifecycle_write_mediation_verified") is False,"Misclassified departmental fixture evidence")
    department_pair=read("paired-web/full-department-login-fixture-identities.txt").split()
    require(len(department_pair)==4 and department_pair[0]=="fixture" and ID.fullmatch(department_pair[1])
            and department_pair[1] not in (api,web) and department_pair[2:]==["api",api],"Departmental fixture identity mismatch")
    read("paired-web/full-lifecycle-read-native.json")
    history=document("paired-web/full-grant-history-browser.json")
    governed=document("paired-web/full-grant-governed-browser.json")
    for report,key in ((history,"reviewer_grant_live_browser_read_checks"),(governed,"governed_reviewer_grant_live_browser_checks")):
        require(type(report.get(key)) is int and report[key]>=26,"Insufficient grant browser acceptance")
        require(report.get("intercepted_api") is False and report.get("production_authorized") is False,"Unsafe grant evidence")
    require(governed.get("actual_browser_posts")==6,"Governed grant browser mutation count mismatch")
    require(history["reviewer_grant_live_browser_read_checks"]>=57 and history.get("explicit_http_mutation_checks")==10,
            "Populated history acceptance incomplete")
    identity=document("paired-web/full-identity-read-browser.json")
    enrollment=document("paired-web/full-identity-governed-browser.json")
    for report,key,minimum in ((identity,"identity_live_browser_checks",16),
                               (enrollment,"governed_identity_live_browser_checks",30),
                               (enrollment,"live_provider_login_checks",14)):
        require(type(report.get(key)) is int and report[key]>=minimum,"Insufficient identity browser acceptance: "+key)
        require(report.get("intercepted_api") is False and report.get("production_authorized") is False,"Unsafe identity evidence")
    commercial=document("paired-web/full-commercial-browser.json")
    require(type(commercial.get("commercial_browser_checks")) is int and commercial["commercial_browser_checks"]>=117,
            "Insufficient commercial browser acceptance")
    for key in ("committed_task_evidence","independent_documentary_review","multi_object_review_and_handover",
                "lost_committed_upload_recovery","lost_committed_outcome_recovery","current_identity_revocation","review_grant_revocation"):
        require(commercial.get(key) is True,"Missing commercial browser invariant: "+key)
    require(commercial.get("production_authorized") is False and commercial.get("production_sign_in") is False,"Unsafe commercial evidence")
    epoch=document("paired-web/full-epoch-read-browser.json")
    require(type(epoch.get("epoch_dashboard_live_checks")) is int and epoch["epoch_dashboard_live_checks"]>=19
            and epoch.get("intercepted_api") is False and epoch.get("production_authorized") is False,"Invalid epoch read evidence")
    require(document("paired-web/full-commercial-identity-readiness.json").get("read_only_transaction") is True,"Missing read-only readiness")
    verifier_records=[json.loads(line) for line in read("paired-web/full-commercial-verifier.txt").splitlines()
                      if line.startswith("{")]
    field_preparation=[v for v in verifier_records if "field_preparation_separate_fixture" in v]
    require(len(field_preparation)==1,"Missing field fixture identity evidence")
    field=field_preparation[0]
    require(field.get("field_preparation_separate_fixture") is True and field.get("networkless_verifier_image_id")==api
            and isinstance(field.get("field_fixture_image_id"),str) and ID.fullmatch(field["field_fixture_image_id"])
            and field["field_fixture_image_id"] not in (api,web) and field.get("production_authorized") is False,
            "Invalid field fixture identity")
    require(any(type(v.get("committed_field_measurement_checks")) is int and v["committed_field_measurement_checks"]>=8
                and v.get("networkless_calculation") is True and v.get("production_authorized") is False for v in verifier_records),
            "Missing committed field measurement verification")
    for probe in ("commercial_native_probe","commercial_read_login_probe","commercial_reviewer_login_probe",
                  "commercial_handover_native_probe","commercial_write_probe","commercial_mediated_api_probe",
                  "commercial_review_write_probe","commercial_mediated_review_probe","commercial_handover_write_probe",
                  "commercial_mediated_handover_probe","commercial_challenge_probe","commercial_source_event_probe",
                  "commercial_source_authority_probe","commercial_source_attested_probe","commercial_source_governance_probe",
                  "commercial_epoch_application_probe","commercial_identity_native_probe","commercial_identity_canonical_probe"):
        read("paired-web/commercial-fixture-"+probe+".txt")
    require("Canonical linkage recovery: 17 manifests matched;" in read("paired-web/full-commercial-grant-recovery.txt"),"Missing populated linkage recovery")
    mutation=document("paired-web/full-epoch-mutation-fixture-browser.json")
    require(type(mutation.get("epoch_scoped_live_browser_checks")) is int and mutation["epoch_scoped_live_browser_checks"]>=34
            and mutation.get("intercepted_api") is False and mutation.get("production_authorized") is False,"Invalid scoped mutation browser evidence")
    pair=read("paired-web/full-epoch-mutation-fixture-identities.txt").split()
    require(len(pair)==4 and pair[0]=="fixture" and ID.fullmatch(pair[1]) and pair[1] not in (api,web)
            and pair[2:]==["web",web],"Mutation fixture identity mismatch")
    mutation_records={}
    for line in read("paired-web/full-epoch-mutation-fixture-server.txt").splitlines():
        if not line.startswith("{"):
            continue
        try:
            report=json.loads(line)
        except json.JSONDecodeError:
            continue
        operation=report.get("epoch_browser_mutation")
        if operation is not None:
            require(operation not in mutation_records and operation in ("transition","review","handover"),"Unexpected mutation receipt")
            require(report.get("persistent_state_verified") is True and report.get("unscoped_object_unchanged") is True
                    and report.get("receipt_immutable") is (operation!="transition") and report.get("production_authorized") is False,
                    "Invalid mutation persistence evidence")
            mutation_records[operation]=report
    require(set(mutation_records)=={"transition","review","handover"},"Incomplete mutation persistence evidence")
    require(read("paired-web/full-epoch-mutation-paired-image-identities.txt").split()==["api",api,"web",web],
            "Exact mutation API identity mismatch")
    runtime_records=[json.loads(line) for line in read("paired-web/full-epoch-mutation-exact-api.jsonl").splitlines()
                     if line.startswith("{")]
    require(runtime_records==[{"exact_epoch_api_operation":op,"clean_runtime":True,"production_authorized":False}
                              for op in ("prepare","transition","review","handover")],"Incomplete exact epoch API lifecycle evidence")
    hashes={}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS","candidate-manifest.json"):
            require(not p.is_symlink(),"Symlink evidence")
            hashes[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    result = {"schema":"aranya.runtime-candidate-evidence.v1","source_commit":commit,
            "api_image_id":api,"web_image_id":web,"artifact_evidence_sha256":hashes,
            "qualification_scope":"synthetic_targeted_and_paired",
            "same_archive_scan_and_sbom_qualified":True,
            "exact_paired_forest_consolidation_browser_qualified":True,
            "exact_paired_grant_browser_qualified":True,
            "exact_paired_identity_browser_qualified":True,
            "departmental_login_separate_fixture_qualified":True,
            "exact_paired_commercial_browser_qualified":True,"exact_paired_epoch_read_browser_qualified":True,
            "commercial_secondary_http_fixture":True,"epoch_mutation_exact_image_qualified":True,
            "epoch_mutation_separate_orchestration_qualified":True,"epoch_mutation_fixture_image_id":pair[1],
            "external_mqtt_harness":True,"separate_testclient_fixture":True,
            "production_authorized":False,"release_authorized":False,
            "default_runtime_security_gate_replaced":False}
    if wolfi:
        result.update(frontend_evidence_profile=profile,exact_paired_governed_forest_recording_qualified=True)
    return result


def verify_preferred_lab_profile(root, *, profile, scope, commit, api, web, manifest_sha256):
    """Review an exact retained candidate; not startup or release authorization.

    All identities and the manifest digest must be supplied by the caller from
    an independently trusted qualification record. No defaults or fallback.
    Preserve the historical evidence manifest and the default-runtime gate.
    """
    require(profile == "wolfi-node24" and scope == "lab",
            "Preferred runtime review requires explicit Wolfi Node24 lab scope")
    require(isinstance(manifest_sha256, str)
            and re.fullmatch(r"[0-9a-f]{64}", manifest_sha256),
            "Expected pinned manifest SHA256")
    root = Path(root)
    path = root / "candidate-manifest.json"
    require(path.is_file() and not path.is_symlink(), "Missing candidate manifest")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == manifest_sha256,
            "Pinned candidate manifest mismatch")
    retained = json.loads(raw)
    computed = verify(root, commit, api, web, profile)
    require(json.dumps(retained, sort_keys=True) == json.dumps(computed, sort_keys=True),
            "Retained candidate evidence no longer reproduces manifest")
    return {
        "schema": "aranya.preferred-lab-runtime-review.v1",
        "profile": profile,
        "scope": scope,
        "source_commit": commit,
        "api_image_id": api,
        "web_image_id": web,
        "candidate_manifest_sha256": manifest_sha256,
        "candidate_evidence_revalidated": True,
        "runtime_major_version_deviation": True,
        "historical_evidence_only": True,
        "runtime_start_authorized": False,
        "default_runtime_security_gate_replaced": False,
        "release_authorized": False,
        "production_authorized": False,
    }

if __name__=="__main__":
    if len(sys.argv) not in (5,6):
        raise SystemExit("Expected evidence root, commit, API ID, web ID and optional profile")
    root=Path(sys.argv[1])
    result=verify(root,*sys.argv[2:],fresh=True)
    (root/"candidate-manifest.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("Exact paired candidate evidence verified; no release authorization")
