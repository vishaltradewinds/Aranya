import test from "node:test";
import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
// Node harness supplies the browser secure-context flag; native Chromium
// acceptance independently exercises the actual secure context and UI.
Object.defineProperty(globalThis,"isSecureContext",{value:true,configurable:true});
if(!globalThis.crypto)Object.defineProperty(globalThis,"crypto",{value:webcrypto});
const {encryptDrafts,decryptDrafts,mergeDrafts,validDraft,MAX_BACKUP_BYTES}=await import("../app/forest/draft-backup.ts");
const scope=(id="a",web="https://forest.example.test",api="https://api.example.test")=>JSON.stringify([web,api,id.repeat(64)]);
const pass="synthetic-fixture-only-passphrase";
const draft=(id="fixture",note="synthetic note")=>({client_event_id:id,kind:"OTHER",observed_at:"2026-01-01T00:00:00Z",note,simulated:true});
const original=[draft()];
const before=JSON.stringify(original);
const file=await encryptDrafts(scope(),original,pass);
test("roundtrip and randomized salt/IV",async()=>{
  assert.deepEqual(await decryptDrafts(scope(),file,pass),original);
  const second=JSON.parse(await encryptDrafts(scope(),original,pass));
  const first=JSON.parse(file);
  assert.notEqual(first.salt,second.salt);assert.notEqual(first.iv,second.iv);
  assert.equal(Buffer.from(first.salt,"base64").length,16);
  assert.equal(Buffer.from(first.iv,"base64").length,12);
  assert.ok(!file.includes(pass)&&!file.includes(original[0].note));
});
for(const [label,wrong] of [["actor or grant scope",scope("b")],["web origin",scope("a","https://other.example.test")],["API origin",scope("a","https://forest.example.test","https://other.example.test")]]){
  test("reject different "+label,async()=>assert.rejects(decryptDrafts(wrong,file,pass)));
}
test("wrong passphrase",async()=>assert.rejects(decryptDrafts(scope(),file,"wrong-fixture-passphrase")));
for(const field of ["salt","iv","ciphertext"]){
  test("tampered "+field,async()=>{
    const envelope=JSON.parse(file);
    const b=Buffer.from(envelope[field],"base64");b[0]^=1;envelope[field]=b.toString("base64");
    await assert.rejects(decryptDrafts(scope(),JSON.stringify(envelope),pass));
  });
}
test("malformed and oversized envelope",async()=>{
  for(const bad of ["{}", "x".repeat(MAX_BACKUP_BYTES+1),JSON.stringify({...JSON.parse(file),token:"forged"}),JSON.stringify({...JSON.parse(file),format:"other"})]){
    await assert.rejects(decryptDrafts(scope(),bad,pass));
  }
});
test("reject malformed and nonsecure scope",async()=>{
  for(const invalid of ["a".repeat(64),scope("a","http://forest.example.test"),scope("a","https://forest.example.test/path"),scope("x")]){
    await assert.rejects(encryptDrafts(invalid,original,pass));
  }
});
test("loopback lab scope",async()=>{
  const local=scope("a","http://127.0.0.1:3000","http://localhost:8000");
  assert.deepEqual(await decryptDrafts(local,await encryptDrafts(local,original,pass),pass),original);
});
test("reject short passphrase and empty draft set",async()=>{
  await assert.rejects(encryptDrafts(scope(),original,"short"));
  await assert.rejects(encryptDrafts(scope(),[],pass));
});
test("merge preserves exact idempotency and rejects conflicting content atomically",()=>{
  assert.deepEqual(mergeDrafts(original,[draft()]),original);
  assert.throws(()=>mergeDrafts(original,[draft("new"),draft("fixture","changed")]),/conflict/);
  assert.equal(JSON.stringify(original),before);
});
test("reject duplicate incoming and current identifiers",()=>{
  assert.throws(()=>mergeDrafts([], [draft(),draft()]));
  assert.throws(()=>mergeDrafts([draft(),draft()],[]));
});
test("queue cap enforced across combined drafts",()=>{
  const full=Array.from({length:20},(_,i)=>draft("item-"+i));
  assert.equal(mergeDrafts(full,[full[0]]).length,20);
  assert.throws(()=>mergeDrafts(full,[draft("overflow")]));
  assert.equal(full.length,20);
});
test("reject authority, malformed and nonsynthetic fields",()=>{
  for(const invalid of [{...draft(),simulated:false},{...draft(),simulated:1},{...draft(),token:"forged"},{...draft(),client_event_id:"signed:fixture"},{...draft(),observed_at:"2026-01-01T00:00:00"},{...draft(),note:"x".repeat(1001)},{...draft(),kind:"CONFIRMED"}]){
    assert.throws(()=>validDraft(invalid));
  }
});
