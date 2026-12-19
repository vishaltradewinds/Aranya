#!/bin/bash
# Rebuild the existing synthetic frontend on a refreshed immutable Distroless digest.
# Diagnostic only: no signature verification, promotion, publication or deployment.
set -euxo pipefail
test -d qualification
test -s qualification/web-upstream-base.txt
docker image inspect aranya-web-qualification >/dev/null
base=$(cat qualification/web-upstream-base.txt)
printf '%s\n' "$base" | grep -E '^gcr\.io/distroless/nodejs22-debian13@sha256:[0-9a-f]{64}$' >/dev/null
docker build --platform linux/amd64 --build-arg BASE="$base" -t aranya-web-upstream-diagnostic -f - . <<'DOCKERFILE'
ARG BASE
FROM aranya-web-qualification AS source
FROM ${BASE}
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=source /usr/local/bin/node /nodejs/bin/node
COPY --from=source --chown=65532:65532 /app /app
USER 65532:65532
EXPOSE 3000
ENTRYPOINT ["/nodejs/bin/node"]
CMD ["/app/node_modules/next/dist/bin/next","start","--hostname","0.0.0.0"]
DOCKERFILE
docker image inspect --format '{{.Id}} {{.Config.User}}' aranya-web-upstream-diagnostic > qualification/web-upstream-image.txt
docker run --rm --network none aranya-web-upstream-diagnostic -e 'const c=require("node:crypto");const t=require("node:tls");t.createSecureContext();if(c.createHash("sha256").update("ARANYA").digest("hex").length!==64)process.exit(1);console.log(JSON.stringify({node:process.version,openssl:process.versions.openssl,uid:process.getuid(),gid:process.getgid(),production_authorized:false}))' > qualification/web-upstream-runtime.json
python - <<'PY'
import json
from pathlib import Path
runtime=json.loads(Path("qualification/web-upstream-runtime.json").read_text())
print("UPSTREAM_DISTROLESS_RUNTIME "+json.dumps(runtime,sort_keys=True))
assert runtime.get("node") == "v22.23.5", "Distroless Node runtime does not match locked Node v22.23.5"
assert runtime.get("uid") == 65532 and runtime.get("gid") == 65532, "Distroless runtime is not the expected non-root identity"
assert runtime.get("production_authorized") is False
PY
docker run --rm --network none --entrypoint /nodejs/bin/node aranya-web-upstream-diagnostic -e 'process.stdout.write(require("node:fs").readFileSync("/app/package-lock.json"))' | cmp frontend/package-lock.json -
module_hash='const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");const rows=[];function walk(p){for(const e of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){const q=path.join(p,e.name),r=path.relative("/app/node_modules",q);if(e.isDirectory())walk(q);else if(e.isSymbolicLink())rows.push(r+" -> "+fs.readlinkSync(q));else if(e.isFile())rows.push(r+" "+crypto.createHash("sha256").update(fs.readFileSync(q)).digest("hex"));else throw Error("unsupported node_modules entry "+r)}}walk("/app/node_modules");process.stdout.write(crypto.createHash("sha256").update(rows.join("\\n")).digest("hex")+"\\n")'
docker run --rm --network none --entrypoint /usr/local/bin/node aranya-web-qualification -e "$module_hash" > qualification/aranya-web-qualification-node-modules.sha256
docker run --rm --network none --entrypoint /nodejs/bin/node aranya-web-upstream-diagnostic -e "$module_hash" > qualification/aranya-web-upstream-diagnostic-node-modules.sha256
cmp qualification/aranya-web-qualification-node-modules.sha256 qualification/aranya-web-upstream-diagnostic-node-modules.sha256
cid=$(docker run -d --network none --cap-drop ALL --security-opt no-new-privileges aranya-web-upstream-diagnostic)
trap 'docker rm -f "$cid" >/dev/null 2>&1 || true' EXIT
ready=0
for i in $(seq 1 30); do
  if docker exec "$cid" /nodejs/bin/node -e 'fetch("http://127.0.0.1:3000/forest").then(async r=>{if(!r.ok||!(await r.text()).includes("Virtual Operations Centre"))process.exit(1)}).catch(()=>process.exit(1))'; then ready=1; break; fi
  sleep 1
done
test "$ready" = 1
printf 'Refreshed upstream base application smoke passed; signature and release remain unverified\n' > qualification/web-upstream-smoke.txt
scanner=aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c
archive="$RUNNER_TEMP/aranya-web-upstream-candidate.tar"
docker save aranya-web-upstream-diagnostic -o "$archive"
archive_sha=$(sha256sum "$archive" | cut -d' ' -f1)
mkdir -p "$RUNNER_TEMP/aranya-upstream-cache"
scan=0
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-upstream-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --scanners vuln --severity HIGH,CRITICAL --format json --exit-code 1 --timeout 5m > qualification/web-upstream-scan.json || scan=$?
docker run --rm -v "$archive:/image.tar:ro" -v "$RUNNER_TEMP/aranya-upstream-cache:/root/.cache/trivy" \
  "$scanner" image --input /image.tar --format cyclonedx --output /dev/stdout > qualification/web-upstream-sbom.cdx.json
read -r image user < qualification/web-upstream-image.txt
test "$user" = 65532:65532
test "$(docker image inspect --format '{{.Id}}' aranya-web-upstream-diagnostic)" = "$image"
python - <<'PY'
import json
from pathlib import Path
doc=json.loads(Path('qualification/web-upstream-scan.json').read_text())
rows=[dict(id=v['VulnerabilityID'],package=v['PkgName'],version=v['InstalledVersion'],
           severity=v['Severity'],fixed=v.get('FixedVersion',''))
      for r in doc.get('Results',[]) for v in r.get('Vulnerabilities') or []]
print('UPSTREAM_FRONTEND_CANDIDATE_SCAN '+json.dumps(dict(findings=len(rows),rows=rows[:150],
      diagnostic_only=True,signature_verified=False,production_authorized=False),sort_keys=True))
assert not rows, 'Refusing refreshed frontend candidate with HIGH/CRITICAL findings'
PY
test "$scan" = 0
python3 infra/qualification/scan_archive_receipt.py "$archive" "$archive_sha" "$image" "$scanner" "$(git rev-parse HEAD)" qualification/web-upstream-scan.json qualification/web-upstream-sbom.cdx.json qualification/web-upstream-scan-receipt.json
echo 'REFRESHED_DISTROLESS_FRONTEND_STRICT_SCAN_PASSED (diagnostic only; signature unverified)'
