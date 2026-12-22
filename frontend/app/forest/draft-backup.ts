/** Explicit encrypted local backup; never a bearer token or offline login. */
export type PendingObservation={client_event_id:string;kind:"SMOKE"|"FLAME"|"HEAT"|"OTHER";observed_at:string;note:string;simulated:true}
const FORMAT="ARANYA-SYNTHETIC-DRAFT-BACKUP/1"
export const MAX_BACKUP_BYTES=128*1024
const MAX_DRAFTS=20
const ITERATIONS=600000
const enc=new TextEncoder()

function exact(v:unknown,fields:string[]):v is Record<string,unknown>{
  return !!v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===fields.length&&fields.every(k=>Object.prototype.hasOwnProperty.call(v,k))
}
export function validDraft(v:unknown):PendingObservation{
  if(!exact(v,["client_event_id","kind","observed_at","note","simulated"])||
    typeof v.client_event_id!=="string"||!/^[A-Za-z0-9_.:-]{1,80}$/.test(v.client_event_id)||v.client_event_id.startsWith("signed:")||
    typeof v.kind!=="string"||!["SMOKE","FLAME","HEAT","OTHER"].includes(v.kind)||
    typeof v.observed_at!=="string"||v.observed_at.length>40||!/(Z|[+-][0-9]{2}:[0-9]{2})$/.test(v.observed_at)||!Number.isFinite(Date.parse(v.observed_at))||
    typeof v.note!=="string"||v.note.length>1000||v.simulated!==true)throw new Error("Invalid synthetic draft")
  return {client_event_id:v.client_event_id,kind:v.kind as PendingObservation["kind"],observed_at:v.observed_at,note:v.note,simulated:true}
}
export function mergeDrafts(current:PendingObservation[],incoming:unknown):PendingObservation[]{
  if(!Array.isArray(incoming)||incoming.length>MAX_DRAFTS||current.length>MAX_DRAFTS)throw new Error("Draft limit exceeded")
  const existing=new Map<string,PendingObservation>()
  for(const row of current){const d=validDraft(row);if(existing.has(d.client_event_id))throw new Error("Duplicate current draft");existing.set(d.client_event_id,d)}
  const ids=new Set<string>()
  for(const row of incoming){
    const d=validDraft(row)
    if(ids.has(d.client_event_id))throw new Error("Duplicate backup draft")
    ids.add(d.client_event_id)
    const old=existing.get(d.client_event_id)
    if(old&&JSON.stringify(old)!==JSON.stringify(d))throw new Error("Draft reference conflict; restore cancelled")
    if(!old)existing.set(d.client_event_id,d)
  }
  if(existing.size>MAX_DRAFTS)throw new Error("Draft limit exceeded")
  return [...existing.values()]
}
function requireCrypto(){
  if(!globalThis.isSecureContext||!globalThis.crypto?.subtle)throw new Error("Secure browser cryptography required")
}
function validateScope(scope:string){
  if(typeof scope!=="string"||scope.length<64||scope.length>2048)throw new Error("Invalid draft scope")
  const tuple:unknown=JSON.parse(scope)
  if(!Array.isArray(tuple)||tuple.length!==3||!tuple.every(v=>typeof v==="string")||
    !/^[0-9a-f]{64}$/.test(tuple[2])||JSON.stringify(tuple)!==scope)throw new Error("Invalid draft scope")
  for(const origin of tuple.slice(0,2)){
    const u=new URL(origin)
    if(u.origin!==origin||!(u.protocol==="https:"||(u.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(u.hostname))))
      throw new Error("Invalid draft origin")
  }
}
function passwordBytes(password:string){
  if(typeof password!=="string"||password.length<12||password.length>128||!password.trim())throw new Error("Use a separate backup passphrase of 12–128 characters")
  return enc.encode(password)
}
async function key(password:string,salt:ArrayBuffer){
  const bytes=passwordBytes(password)
  try{
    const base=await crypto.subtle.importKey("raw",bytes,"PBKDF2",false,["deriveKey"])
    return await crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt,iterations:ITERATIONS},base,
      {name:"AES-GCM",length:256},false,["encrypt","decrypt"])
  }finally{bytes.fill(0)}
}
function b64(bytes:ArrayBuffer){
  let text=""
  for(const n of new Uint8Array(bytes))text+=String.fromCharCode(n)
  return btoa(text)
}
function decode(v:unknown,max:number):ArrayBuffer{
  if(typeof v!=="string"||v.length>Math.ceil(max/3)*4||!/^[A-Za-z0-9+/]+={0,2}$/.test(v))throw new Error("Invalid encrypted backup encoding")
  const raw=atob(v)
  if(raw.length>max||btoa(raw)!==v)throw new Error("Noncanonical encrypted backup")
  const out=new ArrayBuffer(raw.length),bytes=new Uint8Array(out)
  for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i)
  return out
}
export async function encryptDrafts(scope:string,drafts:PendingObservation[],password:string):Promise<string>{
  requireCrypto();validateScope(scope)
  const rows=mergeDrafts([],drafts)
  if(!rows.length)throw new Error("No drafts to back up")
  const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12))
  const k=await key(password,salt.buffer)
  const plain=enc.encode(JSON.stringify({scope,drafts:rows}))
  try{
    const cipher=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:enc.encode(FORMAT),tagLength:128},k,plain)
    const file=JSON.stringify({format:FORMAT,salt:b64(salt.buffer),iv:b64(iv.buffer),ciphertext:b64(cipher)})
    if(enc.encode(file).length>MAX_BACKUP_BYTES)throw new Error("Backup size exceeded")
    return file
  }finally{plain.fill(0)}
}
export async function decryptDrafts(scope:string,file:string,password:string):Promise<PendingObservation[]>{
  requireCrypto();validateScope(scope)
  if(typeof file!=="string"||enc.encode(file).length>MAX_BACKUP_BYTES)throw new Error("Backup size exceeded")
  let bytes:Uint8Array|undefined
  try{
    const v:unknown=JSON.parse(file)
    if(!exact(v,["format","salt","iv","ciphertext"])||v.format!==FORMAT)throw new Error("Invalid backup format")
    const salt=decode(v.salt,16),iv=decode(v.iv,12),cipher=decode(v.ciphertext,MAX_BACKUP_BYTES)
    if(salt.byteLength!==16||iv.byteLength!==12||cipher.byteLength<16)throw new Error("Invalid backup dimensions")
    const k=await key(password,salt)
    bytes=new Uint8Array(await crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:enc.encode(FORMAT),tagLength:128},k,cipher))
    const data:unknown=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes))
    if(!exact(data,["scope","drafts"])||data.scope!==scope)throw new Error("Scope mismatch")
    const rows=mergeDrafts([],data.drafts)
    if(!rows.length)throw new Error("Empty backup")
    return rows
  }catch{throw new Error("Backup cannot be opened for this authorized scope; check file and passphrase")}
  finally{bytes?.fill(0)}
}
