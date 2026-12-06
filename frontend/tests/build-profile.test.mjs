import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { inspectBuildProfile, enforceBuildProfile } from "../scripts/build-profile.mjs";

const lab={ARANYA_WEB_PROFILE:"lab"};
const staging={ARANYA_WEB_PROFILE:"staging",ARANYA_WEB_DOMAIN:"forest",
  NEXT_PUBLIC_ARANYA_API_URL:"https://api.example.test",NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB:"false"};
test("explicit lab defaults",()=>assert.deepEqual(enforceBuildProfile(lab),{
  profile:"lab",domain:"combined_lab",apiOrigin:"http://localhost:8000",credentialLab:false,
  syntheticOnly:true,productionAuthorized:false,buildAuthorized:true}));
test("lab Docker profile",()=>assert.equal(enforceBuildProfile({...lab,
  NEXT_PUBLIC_ARANYA_API_URL:"http://127.0.0.1:8000",NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB:"true"}).credentialLab,true));
test("lab HTTPS profile",()=>assert.equal(enforceBuildProfile({...lab,NEXT_PUBLIC_ARANYA_API_URL:"https://lab.example.test"}).buildAuthorized,true));
test("missing or invalid profile",()=>{for(const p of [undefined,"","prod","PRODUCTION"])assert.throws(()=>enforceBuildProfile({ARANYA_WEB_PROFILE:p}));});
test("lab non-loopback plaintext denied",()=>assert.throws(()=>enforceBuildProfile({...lab,NEXT_PUBLIC_ARANYA_API_URL:"http://example.test"})));
test("invalid credential flag denied",()=>assert.throws(()=>inspectBuildProfile({...lab,NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB:"yes"})));
test("origin credentials, path, query, fragment denied",()=>{for(const value of ["https://a:b@api.example.test","https://api.example.test/api","https://api.example.test?","https://api.example.test#"," https://api.example.test","https://api.example.test\\"]){assert.throws(()=>inspectBuildProfile({...staging,NEXT_PUBLIC_ARANYA_API_URL:value}));}});
test("managed explicit origin required",()=>assert.throws(()=>inspectBuildProfile({...staging,NEXT_PUBLIC_ARANYA_API_URL:undefined})));
test("managed non-HTTPS and loopback denied",()=>{for(const value of ["http://api.example.test","https://localhost","https://127.0.0.1","https://[::1]","https://app.localhost","https://localhost."])assert.throws(()=>inspectBuildProfile({...staging,NEXT_PUBLIC_ARANYA_API_URL:value}));});
test("managed credential lab denied",()=>assert.throws(()=>inspectBuildProfile({...staging,NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB:"true"})));
test("managed combined or missing domain denied",()=>{for(const domain of ["combined_lab","",undefined])assert.throws(()=>inspectBuildProfile({...staging,ARANYA_WEB_DOMAIN:domain}));});
test("managed staging valid configuration remains HOLD",()=>{assert.equal(inspectBuildProfile(staging).buildAuthorized,false);assert.throws(()=>enforceBuildProfile(staging),/HOLD/);});
test("managed production valid configuration remains HOLD",()=>{const p={...staging,ARANYA_WEB_PROFILE:"production",ARANYA_WEB_DOMAIN:"economy"};assert.equal(inspectBuildProfile(p).productionAuthorized,false);assert.throws(()=>enforceBuildProfile(p),/HOLD/);});

test("lab Docker context includes only the explicit build guard inputs",()=>{
  const ignore=readFileSync(new URL("../.dockerignore",import.meta.url),"utf8").split(/\r?\n/);
  const docker=readFileSync(new URL("../Dockerfile.lab",import.meta.url),"utf8");
  for(const name of ["next.config.mjs","scripts/","scripts/build-profile.mjs","scripts/check-build-profile.mjs"])
    assert.ok(ignore.includes("!"+name),name+" absent from context");
  assert.ok(!ignore.includes("!scripts/**"));
  assert.ok(ignore.includes("**/.env*")&&ignore.includes("**/*.pem")&&ignore.includes("**/*.key"));
  assert.match(docker,/^COPY next\.config\.mjs \.\/next\.config\.mjs$/m);
  assert.match(docker,/^COPY scripts\/build-profile\.mjs scripts\/check-build-profile\.mjs \.\/scripts\/$/m);
});
