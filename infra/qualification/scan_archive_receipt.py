"""Controlled-harness archive provenance, not a signature or release approval."""
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path, PurePosixPath

SCANNER = "aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c"
def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def create_receipt(archive, archive_sha, image, scanner, commit, scan, sbom):
    require(re.fullmatch(r"[0-9a-f]{64}", archive_sha) and re.fullmatch(r"sha256:[0-9a-f]{64}", image)
            and re.fullmatch(r"[0-9a-f]{40}", commit) and scanner == SCANNER, "Invalid identity")
    require(digest(archive) == archive_sha, "Archive changed during scan")
    with tarfile.open(archive, "r:") as tar:
        members = {}
        for m in tar.getmembers():
            require(not PurePosixPath(m.name).is_absolute() and ".." not in PurePosixPath(m.name).parts
                    and m.name not in members and (m.isfile() or m.isdir()), "Unsafe archive")
            members[m.name] = m
        def read(name, limit):
            m = members.get(name)
            require(m is not None and m.isfile() and 0 < m.size <= limit, "Invalid archive metadata")
            with tar.extractfile(m) as stream:
                return stream.read()
        manifest = json.loads(read("manifest.json", 1024*1024))
        require(isinstance(manifest, list) and len(manifest) == 1, "Expected one image")
        config = read(manifest[0]["Config"], 4*1024*1024)
        require("sha256:"+hashlib.sha256(config).hexdigest() == image, "Archive config mismatch")
        cfg = json.loads(config)
        require(cfg.get("os") == "linux" and cfg.get("architecture") == "amd64", "Wrong platform")
    v = json.loads(Path(scan).read_text())
    rows = v.get("Results")
    require(isinstance(rows,list) and rows and all(isinstance(row,dict) for row in rows)
            and not any(row.get("Vulnerabilities") for row in rows), "Strict scan failed")
    require(v.get("Metadata",{}).get("ImageID") in (None,image), "Scanner image mismatch")
    b = json.loads(Path(sbom).read_text())
    require(b.get("bomFormat") == "CycloneDX" and isinstance(b.get("components"),list) and b["components"], "Missing SBOM")
    return dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",source_commit=commit,image_id=image,
                archive_sha256=archive_sha,scanner=scanner,scan_sha256=digest(scan),sbom_sha256=digest(sbom),
                archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)

if __name__=="__main__":
    require(len(sys.argv)==9,"Expected eight arguments")
    *args,out=sys.argv[1:]
    Path(out).write_text(json.dumps(create_receipt(*args),sort_keys=True,indent=2)+"\n")
