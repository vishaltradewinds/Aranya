#!/bin/bash
# Shared diagnostic frontend build; never publish or deploy.
set -euo pipefail
test -d qualification
docker image inspect aranya-web-qualification >/dev/null
tag=gcr.io/distroless/nodejs22-debian13:nonroot
docker pull --platform linux/amd64 "$tag"
pinned=$(docker image inspect --format '{{index .RepoDigests 0}}' "$tag")
printf '%s\\n' "$pinned" | grep -E '^gcr\\.io/distroless/nodejs22-debian13@sha256:[0-9a-f]{64}$' >/dev/null
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$tag")" = linux/amd64
printf '%s\\n' "$pinned" > qualification/web-candidate-base.txt
docker build --platform linux/amd64 --build-arg BASE="$pinned" -t aranya-web-candidate -f - . <<'DOCKERFILE'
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
docker image inspect --format '{{.Id}} {{.Config.User}}' aranya-web-candidate > qualification/web-candidate-image.txt
docker run --rm aranya-web-candidate -e 'if(process.getuid()!==65532)process.exit(1); console.log(process.version)' > qualification/web-candidate-node.txt
cid=$(docker run -d --network none aranya-web-candidate)
trap 'docker rm -f "$cid" >/dev/null 2>&1 || true' EXIT
ready=0
for i in $(seq 1 30); do
  if docker exec "$cid" /nodejs/bin/node -e 'fetch("http://127.0.0.1:3000/forest").then(async r=>{if(!r.ok||!(await r.text()).includes("Virtual Operations Centre"))process.exit(1)}).catch(()=>process.exit(1))'; then ready=1; break; fi
  sleep 1
done
test "$ready" = 1
printf 'Synthetic frontend smoke passed; not integrated or release approved\n' > qualification/web-candidate-smoke.txt
