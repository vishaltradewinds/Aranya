"""Clean hosted runner acceptance of explicitly retained synthetic image bytes."""
import json
import os
import subprocess
import sys
from pathlib import Path
from retain_qualified_images import require,digest,verify_archive,verified_custody_evidence

def main(bundle,evidence):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch","Hosted dispatch only")
    bundle,evidence=Path(bundle),Path(evidence)
    report=json.loads((bundle/"custody.json").read_text())
    checkout_commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    manifest,checkout=verified_custody_evidence(evidence,os.environ["GITHUB_RUN_ID"],
                                                os.environ["GITHUB_RUN_ATTEMPT"],checkout_commit)
    require(report.get("checkout")==checkout,"Custody checkout mismatch")
    require(report.get("archive_config_identity_verified") is True
            and report.get("independent_clean_load_verified") is False
            and report.get("byte_reproducibility_claimed") is False,"Unexpected custody claim")
    require({p.name for p in bundle.iterdir()}=={"custody.json","SHA256SUMS","api.docker.tar.gz","web.docker.tar.gz"},
            "Unexpected custody bundle contents")
    require(all(p.is_file() and not p.is_symlink() for p in bundle.iterdir()),"Unsafe custody bundle file")
    expected_sums={p.name:digest(p) for p in bundle.iterdir() if p.name!="SHA256SUMS"}
    require((bundle/"SHA256SUMS").read_text().splitlines()==
            [expected_sums[n]+"  "+n for n in sorted(expected_sums)],"Custody checksum inventory mismatch")
    require(report["candidate_manifest_sha256"]==digest(evidence/"candidate-manifest.json"),"Manifest mismatch")
    require(report["schema"]=="aranya.lab-image-custody.v1" and report["production_authorized"] is False and report["release_authorized"] is False and report["registry_published"] is False,"Unsafe custody report")
    require(manifest["production_authorized"] is False and manifest["release_authorized"] is False,"Unsafe candidate manifest")
    require(report["checkout"]["checkout"]==manifest["source_commit"],"Source mismatch")
    require(report["checkout"]["run_id"]==os.environ["GITHUB_RUN_ID"] and report["checkout"]["run_attempt"]==os.environ["GITHUB_RUN_ATTEMPT"],"Unexpected run provenance")
    require(len(report["images"])==2,"Expected image pair")
    preflight=[]
    for row,(file,tag,user,key) in zip(report["images"],[
        ("api.docker.tar.gz","aranya-api-wolfi-diagnostic:latest","10001:10001","api_image_id"),
        ("web.docker.tar.gz","aranya-web-openssl-diagnostic:latest","65532:65532","web_image_id")]):
        image=manifest[key]
        require(row["file"]==file and row["image_id"]==image and row["tag"]==tag,"Unexpected image record")
        path=bundle/file
        require(not path.is_symlink() and path.is_file(),"Invalid archive")
        verified=verify_archive(path,image,tag,user)
        require(all(row.get(k)==v for k,v in verified.items()),"Archive metadata mismatch")
        for target in (tag,image):
            require(subprocess.run(["docker","image","inspect",target],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0,"Runner already contains candidate")
        preflight.append((path,image,tag,user))
    # Validate both archives and both absent image identities before loading either.
    for path,image,tag,user in preflight:
        subprocess.run(["docker","load","-i",str(path)],check=True,stdout=subprocess.DEVNULL)
        actual=subprocess.check_output(["docker","image","inspect","--format","{{.Id}} {{.Config.User}} {{.Os}}/{{.Architecture}}",tag],text=True).strip()
        require(actual==image+" "+user+" linux/amd64","Restored identity mismatch")
    print(json.dumps(dict(schema="aranya.lab-image-clean-load.v1",source_commit=manifest["source_commit"],
        candidate_manifest_sha256=report["candidate_manifest_sha256"],api_image_id=manifest["api_image_id"],
        web_image_id=manifest["web_image_id"],independent_clean_load_verified=True,full_candidate_evidence_revalidated=True,
        both_archives_preflight_verified=True,byte_reproducibility_claimed=False,
        production_authorized=False,release_authorized=False),sort_keys=True))

if __name__=="__main__":
    require(len(sys.argv)==3,"Expected custody and evidence directories")
    main(*sys.argv[1:])
