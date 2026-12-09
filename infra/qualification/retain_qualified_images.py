"""Export qualified synthetic images only; no registry, promotion or deployment."""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
from release_candidate_evidence import verify as verify_candidate

ID = re.compile(r"sha256:[0-9a-f]{64}")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify_archive(path, image, tag, user):
    require(ID.fullmatch(image), "Invalid image ID")
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        names = {}
        for member in members:
            name = member.name
            require(not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts,
                    "Unsafe archive path")
            require(name not in names and (member.isfile() or member.isdir()), "Unsafe archive member")
            names[name] = member
        def read(name, limit):
            member = names.get(name)
            require(member is not None and member.isfile() and 0 < member.size <= limit, "Missing or invalid archive metadata")
            return archive.extractfile(member).read()
        manifest = json.loads(read("manifest.json", 1024*1024))
        require(isinstance(manifest,list) and len(manifest)==1, "Expected single image")
        entry = manifest[0]
        require(entry.get("RepoTags")==[tag], "Unexpected image tag")
        config_bytes = read(entry["Config"], 4*1024*1024)
        require("sha256:"+hashlib.sha256(config_bytes).hexdigest()==image, "Archive config digest mismatch")
        config = json.loads(config_bytes)
        require(config.get("os")=="linux" and config.get("architecture")=="amd64", "Unexpected platform")
        require(config.get("config",{}).get("User")==user, "Unexpected runtime user")
        layers = entry.get("Layers")
        require(isinstance(layers,list) and layers and len(layers)==len(config["rootfs"]["diff_ids"]), "Incomplete layer inventory")
        for layer,expected in zip(layers,config["rootfs"]["diff_ids"]):
            require(ID.fullmatch(expected),"Invalid layer diff ID")
            require(layer in names and names[layer].isfile() and names[layer].size>0,"Missing layer")
            with archive.extractfile(names[layer]) as raw:
                magic=raw.read(4)
                raw.seek(0)
                require(magic!=b"\x28\xb5\x2f\xfd","Unsupported zstd layer; fail closed")
                if magic.startswith(b"\x1f\x8b"):
                    with gzip.GzipFile(fileobj=raw) as decoded:
                        actual=hashlib.file_digest(decoded,"sha256").hexdigest()
                else:
                    actual=hashlib.file_digest(raw,"sha256").hexdigest()
                require("sha256:"+actual==expected,"Layer diff ID mismatch")
        return {"image_id":image,"tag":tag,"platform":"linux/amd64","user":user,
                "layer_count":len(layers),"layer_diff_ids_verified":True,"archive_bytes":path.stat().st_size,"archive_sha256":digest(path)}

def frontend_tag(manifest):
    profile=manifest.get("frontend_evidence_profile","debian-openssl")
    tags={"debian-openssl":"aranya-web-openssl-diagnostic:latest",
          "wolfi-node24":"aranya-web-wolfi-diagnostic:latest"}
    require(profile in tags,"Unknown frontend custody profile")
    return tags[profile]

def verified_custody_evidence(root, run_id, run_attempt, checkout_commit):
    """Recompute the entire candidate manifest; never trust a copied summary."""
    root=Path(root)
    source=root/"candidate-manifest.json"
    require(source.is_file() and not source.is_symlink(),"Missing candidate manifest")
    manifest=json.loads(source.read_text())
    require(manifest.get("source_commit")==checkout_commit,"Checked-out source mismatch")
    # Reject substitutions, missing or additional evidence, and unsafe qualification flags.
    profile=manifest.get("frontend_evidence_profile","debian-openssl")
    frontend_tag(manifest)
    computed=verify_candidate(root,checkout_commit,manifest["api_image_id"],manifest["web_image_id"],profile)
    require(manifest==computed,"Candidate evidence no longer reproduces manifest")
    checkout=json.loads((root/"checkout-provenance.json").read_text())
    require(checkout.get("checkout")==checkout_commit and checkout.get("pr_head")==checkout_commit
            and checkout.get("event")=="workflow_dispatch" and checkout.get("run_id")==run_id
            and checkout.get("run_attempt")==run_attempt and checkout.get("lab_only") is True
            and checkout.get("platform")=="linux/amd64" and checkout.get("frontend_credential_lab") is True
            and checkout.get("frontend_api_url")=="http://127.0.0.1:8000"
            and checkout.get("byte_reproducibility_claimed") is False
            and checkout.get("production_authorized") is False,"Unexpected checkout provenance")
    return manifest,checkout

def main(root, output):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch",
            "Explicit hosted dispatch required")
    root,output=Path(root),Path(output)
    require(output.is_dir() and not any(output.iterdir()),"Expected empty output")
    source=root/"candidate-manifest.json"
    checkout_commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    manifest,checkout=verified_custody_evidence(root,os.environ["GITHUB_RUN_ID"],
                                                os.environ["GITHUB_RUN_ATTEMPT"],checkout_commit)
    rows=[]
    for name,tag,user,key in (
            ("api","aranya-api-wolfi-diagnostic:latest","10001:10001","api_image_id"),
            ("web",frontend_tag(manifest),"65532:65532","web_image_id")):
        image=manifest[key]
        actual=subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",tag],text=True).strip()
        require(actual==image and ID.fullmatch(image),"Tagged image mismatch")
        path=output/(name+".docker.tar.gz")
        with path.open("xb") as raw, gzip.GzipFile(filename="",mode="wb",fileobj=raw,mtime=0,compresslevel=3) as zipped:
            with subprocess.Popen(["docker","save",tag],stdout=subprocess.PIPE) as proc:
                while block:=proc.stdout.read(1024*1024):
                    zipped.write(block)
                require(proc.wait()==0,"Docker save failed")
        row=verify_archive(path,image,tag,user)
        row["file"]=path.name
        rows.append(row)
    report={"schema":"aranya.lab-image-custody.v1","candidate_manifest_sha256":digest(source),
            "checkout":checkout,"images":rows,"archive_config_identity_verified":True,
            "independent_clean_load_verified":False,"registry_published":False,"production_authorized":False,
            "release_authorized":False,"byte_reproducibility_claimed":False}
    (output/"custody.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    with (output/"SHA256SUMS").open("x") as f:
        for path in sorted(output.iterdir()):
            if path.name!="SHA256SUMS":
                f.write(digest(path)+"  "+path.name+"\n")
    print("Qualified lab image archives prepared; independent clean-load acceptance and durable retention pending")

if __name__=="__main__":
    require(len(sys.argv)==3,"Expected evidence and output directories")
    main(*sys.argv[1:])
