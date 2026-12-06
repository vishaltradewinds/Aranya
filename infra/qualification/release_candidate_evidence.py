"""Verify retained qualification evidence; never authorize production release."""
import hashlib
import json
import re
import sys
from pathlib import Path

ID = re.compile(r"sha256:[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def verify(root, commit, api, web):
    root = Path(root)
    require(SHA.fullmatch(commit) and ID.fullmatch(api) and ID.fullmatch(web) and api != web,
            "Invalid source or image identity")
    def read(name):
        p = root / name
        require(p.is_file() and not p.is_symlink() and p.stat().st_size > 0, "Missing evidence: "+name)
        return p.read_text()
    def document(name):
        return json.loads(read(name))
    require(read("source-commit.txt").strip() == commit, "Source commit mismatch")
    require(re.fullmatch(r"cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}",read("base.txt").strip()),"Unpinned base")
    require(read("image.txt").split() == [api,"10001:10001"],"API identity mismatch")
    require(read("paired-web/web-openssl-image.txt").split() == [web,"65532:65532"],"Web identity mismatch")
    for name in ("native-image.txt","native-mqtt-image.txt"):
        require(read(name).strip()==api,"Native image mismatch: "+name)
    require(read("paired-web/web-openssl-browser-image.txt").strip()==web,"Browser image mismatch")
    for name in ("paired-web/paired-image-identities.txt","paired-web/full-paired-image-identities.txt","paired-web/full-grant-paired-image-identities.txt","paired-web/full-identity-paired-image-identities.txt"):
        require(read(name).split()==["api",api,"web",web],"Paired image mismatch: "+name)
    for name,os_type,image in (("scan.json","wolfi",api),("paired-web/web-openssl-audit.json","debian",web)):
        scan=document(name)
        results=scan.get("Results",[])
        require(any(r.get("Class")=="os-pkgs" and r.get("Type")==os_type for r in results),"Missing OS scan: "+name)
        require(not any(r.get("Vulnerabilities") for r in results),"Vulnerability gate failed: "+name)
        # Trivy may report an image ID for a docker archive. If present it
        # must agree; the workflow also verifies the exact scanned image tag.
        recorded=scan.get("Metadata",{}).get("ImageID")
        require(recorded is None or recorded==image,"Scanner image mismatch: "+name)
    for name in ("sbom.cdx.json","paired-web/web-openssl-sbom.cdx.json"):
        sbom=document(name)
        require(sbom.get("bomFormat")=="CycloneDX" and sbom.get("components"),"Missing SBOM: "+name)
    for name in ("native-ownership.json","native-tenant-security.json","native-evidence.json",
                 "native-tls.txt","native-recovery.txt","native-mqtt.txt","paired-web/web-openssl-browser.txt",
                 "paired-web/full-department-browser.txt","paired-web/full-gateway-browser.txt",
                 "paired-web/full-dossier-http.txt","paired-web/full-dossier-fixture.txt"):
        read(name)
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
    hashes={}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS","candidate-manifest.json"):
            require(not p.is_symlink(),"Symlink evidence")
            hashes[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    return {"schema":"aranya.runtime-candidate-evidence.v1","source_commit":commit,
            "api_image_id":api,"web_image_id":web,"artifact_evidence_sha256":hashes,
            "qualification_scope":"synthetic_targeted_and_paired",
            "exact_paired_grant_browser_qualified":True,
            "exact_paired_identity_browser_qualified":True,
            "external_mqtt_harness":True,"separate_testclient_fixture":True,
            "production_authorized":False,"release_authorized":False,
            "default_runtime_security_gate_replaced":False}

if __name__=="__main__":
    if len(sys.argv)!=5:
        raise SystemExit("Expected evidence root, commit, API ID and web ID")
    root=Path(sys.argv[1])
    result=verify(root,*sys.argv[2:])
    (root/"candidate-manifest.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("Exact paired candidate evidence verified; no release authorization")
