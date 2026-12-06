"use client"

import {useEffect,useRef,useState} from "react"

type Entry={id:string;action:string;target_id:string;created_at:string;expires_at:string;state:string}
type Receipt={request_id:string;target_id:string;request_digest:string;result_digest:string;before_epoch:number|null;after_epoch:number;executed_at:string}
const API=process.env.NEXT_PUBLIC_ARANYA_API_URL||"http://localhost:8000"
const id=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9_-]{1,40}$/.test(v)
const digest=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=2147483647
const date=(v:unknown):v is string=>typeof v==="string"&&v.length<=64&&Number.isFinite(Date.parse(v))
class Denied extends Error{constructor(readonly status:number){super("Request denied or unavailable")}}
async function get(token:string,path:string,signal:AbortSignal):Promise<unknown>{
  const url=new URL(API)
  if(!(url.protocol==="https:"||(url.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(url.hostname)))||url.username||url.password||url.search||url.hash||url.pathname!=="/")throw new Error("Untrusted API origin")
  const r=await fetch(url.origin+path,{headers:{Authorization:"Bearer "+token},signal,cache:"no-store",redirect:"error",credentials:"omit"})
  if(!r.ok)throw new Denied(r.status)
  return r.json()
}
function list(value:unknown):Entry[]{
  const v=value as {requests?:Entry[];mutation_enabled?:boolean}
  if(!v||v.mutation_enabled!==false||!Array.isArray(v.requests)||v.requests.length>100||
    new Set(v.requests.map(r=>r?.id)).size!==v.requests.length||
    v.requests.some(r=>!r||!id(r.id)||!id(r.target_id)||!["INVITE","ACTIVATE","REVOKE"].includes(r.action)||
      !["PENDING","APPROVED","EXECUTED","EXPIRED"].includes(r.state)||!date(r.created_at)||!date(r.expires_at)))throw new Error("Unexpected request response")
  return v.requests
}
function receipt(value:unknown,entry:Entry):Receipt{
  const r=value as Receipt
  if(!r||r.request_id!==entry.id||r.target_id!==entry.target_id||!digest(r.request_digest)||!digest(r.result_digest)||
    !epoch(r.after_epoch)||!date(r.executed_at)||
    !(entry.action==="INVITE"?r.before_epoch===null&&r.after_epoch===0:
      epoch(r.before_epoch)&&r.after_epoch===r.before_epoch+1))throw new Error("Unexpected receipt")
  return r
}

export default function Administration(){
  const [input,setInput]=useState("")
  const [token,setToken]=useState("")
  const [records,setRecords]=useState<Entry[]>([])
  const [selected,setSelected]=useState<Entry|null>(null)
  const [evidence,setEvidence]=useState<Receipt|null>(null)
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState("")
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(note="Disconnected. Administration records cleared."){
    pending.current?.abort();pending.current=null;setInput("");setToken("");setRecords([]);setSelected(null);setEvidence(null);setBusy(false);setMessage(note)
  }
  async function run(fn:(signal:AbortSignal)=>Promise<void>){
    if(pending.current)return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("");setEvidence(null)
    try{await fn(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof Denied&&(error.status===401||error.status===403)){disconnect("Access denied or authority revoked. Administration records cleared.");return}
      disconnect("Administration service unavailable or response invalid. No operation performed.")
    }finally{
      if(!controller.signal.aborted){pending.current=null;setBusy(false)}
    }
  }
  async function reload(key:string,signal:AbortSignal){
    const rows=list(await get(key,"/api/v1/identity/requests",signal))
    if(signal.aborted)return
    setRecords(rows);setSelected(null);setEvidence(null);setToken(key);setInput("")
  }
  return <main className="aranya-shell"><section className="aranya-world">
    <div className="topline"><span>ARANYA</span><span className="status">Production HOLD</span></div>
    <div className="welcome"><p className="kicker">NATURE-BASED ECONOMY / GOVERNED ACCESS</p>
      <a className="domain-back" href="/economy">Return to economy workspace</a>
      <h1>Stakeholder administration</h1><p>Review authorized lifecycle requests and recover historical execution receipts.</p>
    </div>
    <section className="walk-panel" aria-label="Administration qualification">
      <div className="walk-label">READ-ONLY QUALIFICATION CANDIDATE</div>
      <p>Separate administration credentials are required. Registration, approval and execution are not available in this workspace. The production administration service is not enabled.</p>
    </section>
    {!token?<form className="walk-panel" onSubmit={e=>{e.preventDefault();if(input.trim())void run(signal=>reload(input.trim(),signal))}}>
      <label htmlFor="identity-token">Administration access token</label>
      <div className="ask-row"><input id="identity-token" type="password" autoComplete="off" maxLength={8192} value={input} disabled={busy} onChange={e=>setInput(e.target.value)}/>
      <button disabled={busy||!input.trim()}>Connect administration</button></div>
      <p>Tokens are kept in page memory only. No offline records or automatic retries.</p>
    </form>:<section className="walk-panel" aria-label="Authorized administration requests">
      <div className="walk-actions"><button disabled={busy} onClick={()=>void run(signal=>reload(token,signal))}>Refresh requests</button><button onClick={()=>disconnect()}>Disconnect administration</button></div>
      <div className="identity-counts">{["PENDING","APPROVED","EXECUTED","EXPIRED"].map(state=><div className="journey-card" key={state}><strong>{records.filter(r=>r.state===state).length}</strong><span>{state} · returned records</span></div>)}</div>
      <h2>Administration requests</h2>
      <p>Up to 100 authorized records. Counts reflect only the returned page.</p>
      {records.length===0?<p>No authorized requests returned.</p>:<div className="identity-requests">
        {records.map(row=><button key={row.id} className="journey-card identity-request" disabled={busy} aria-pressed={selected?.id===row.id} onClick={()=>{setSelected(row);setEvidence(null)}}>
          <b>{row.action} · {row.state}</b><span>Target: {row.target_id}</span><span>Request: {row.id}</span>
        </button>)}
      </div>}
      {selected&&<section className="journey-card" aria-label="Selected administration request">
        <h3>{selected.action} · {selected.state}</h3><span>Target: {selected.target_id}</span><span>Request: {selected.id}</span>
        <span>Created: {selected.created_at}</span><span>Expires: {selected.expires_at}</span>
        <button className="economy-action" disabled={busy||selected.state!=="EXECUTED"} onClick={()=>void run(async signal=>{
          const result=receipt(await get(token,"/api/v1/identity/requests/"+encodeURIComponent(selected.id)+"/receipt",signal),selected)
          if(!signal.aborted)setEvidence(result)
        })}>Recover execution receipt</button>
      </section>}
      {evidence&&<section className="journey-card identity-receipt" aria-label="Verified receipt response">
        <h3>Historical execution receipt</h3><span>Request: {evidence.request_id}</span><span>Target: {evidence.target_id}</span>
        <span>Epoch: {evidence.before_epoch===null?"Initial enrollment":evidence.before_epoch} → {evidence.after_epoch}</span>
        <span>Executed: {evidence.executed_at}</span><span>Request digest: {evidence.request_digest}</span><span>Result digest: {evidence.result_digest}</span>
        <p>Receipt shape and request linkage checked. This is not a new execution or proof of current account status.</p>
      </section>}
    </section>}
    <div className="walk-panel" role="status" aria-live="polite">{busy?"Loading authorized records…":message||"No administrative mutation enabled."}</div>
  </section></main>
}
