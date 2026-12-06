"use client"

import {useEffect,useRef,useState} from "react"
import ReviewerGrants from "./reviewer-grants"

type Entry={id:string;action:string;target_id:string;created_at:string;expires_at:string;state:string;request_digest?:string;can_approve?:boolean;can_execute?:boolean;authority_ref?:string;target_role?:string|null;expected_epoch?:number|null;identity_binding?:string|null}
type Authority={action:string;authority_ref:string}
type Profile={requests:Entry[];mutation_enabled:boolean;access_profile?:string;creation_authorities?:Authority[];session_expires?:number;production_authorized?:boolean}
type Receipt={request_id:string;target_id:string;request_digest:string;result_digest:string;before_epoch:number|null;after_epoch:number;executed_at:string}
const API=process.env.NEXT_PUBLIC_ARANYA_API_URL||"http://localhost:8000"
const id=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9_-]{1,40}$/.test(v)
const digest=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=2147483647
const date=(v:unknown):v is string=>typeof v==="string"&&v.length<=64&&Number.isFinite(Date.parse(v))
class Denied extends Error{constructor(readonly status:number){super("Request denied or unavailable")}}
async function get(token:string,path:string,signal:AbortSignal,body?:Record<string,unknown>):Promise<unknown>{
  const url=new URL(API)
  if(!(url.protocol==="https:"||(url.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(url.hostname)))||url.username||url.password||url.search||url.hash||url.pathname!=="/")throw new Error("Untrusted API origin")
  const r=await fetch(url.origin+path,{method:body?"POST":"GET",headers:{Authorization:"Bearer "+token,...(body?{"Content-Type":"application/json"}:{})},body:body?JSON.stringify(body):undefined,signal,cache:"no-store",redirect:"error",credentials:"omit"})
  if(!r.ok)throw new Denied(r.status)
  return r.json()
}
function list(value:unknown):Profile{
  const v=value as Profile
  if(!v||typeof v.mutation_enabled!=="boolean"||!Array.isArray(v.requests)||v.requests.length>100||
    new Set(v.requests.map(r=>r?.id)).size!==v.requests.length||
    v.requests.some(r=>!r||!id(r.id)||!id(r.target_id)||!["INVITE","ACTIVATE","REVOKE"].includes(r.action)||
      !["PENDING","APPROVED","EXECUTED","EXPIRED"].includes(r.state)||!date(r.created_at)||!date(r.expires_at)))throw new Error("Unexpected request response")
  if(v.mutation_enabled&&(
    v.access_profile!=="GOVERNED_IDENTITY_LAB"||v.production_authorized!==false||
    !Number.isInteger(v.session_expires)||v.session_expires!<=Date.now()/1000||v.session_expires!>Date.now()/1000+300||
    !Array.isArray(v.creation_authorities)||v.creation_authorities.length>100||v.creation_authorities.some(a=>!a||!["INVITE","ACTIVATE","REVOKE"].includes(a.action)||typeof a.authority_ref!=="string"||!a.authority_ref)||
    v.requests.some(r=>!digest(r.request_digest)||typeof r.can_approve!=="boolean"||typeof r.can_execute!=="boolean"||typeof r.authority_ref!=="string"||!r.authority_ref||
      (r.action==="INVITE"?(!["PRODUCER","FPO","AGGREGATOR","PROCESSOR","BUYER","TRANSPORTER","WAREHOUSE","RESEARCH"].includes(r.target_role??"")||!digest(r.identity_binding)||r.expected_epoch!==null):
      (!epoch(r.expected_epoch)||r.target_role!==null||r.identity_binding!==null)))))throw new Error("Invalid governed profile")
  return v
}
function receipt(value:unknown,entry:Entry):Receipt{
  const r=value as Receipt
  if(!r||r.request_id!==entry.id||r.target_id!==entry.target_id||!digest(r.request_digest)||!digest(r.result_digest)||(entry.request_digest!==undefined&&entry.request_digest!==r.request_digest)||
    !epoch(r.after_epoch)||!date(r.executed_at)||
    !(entry.action==="INVITE"?r.before_epoch===null&&r.after_epoch===0:
      epoch(r.before_epoch)&&r.after_epoch===r.before_epoch+1))throw new Error("Unexpected receipt")
  return r
}

export default function Administration(){
  const [input,setInput]=useState("")
  const [token,setToken]=useState("")
  const [records,setRecords]=useState<Entry[]>([])
  const [profile,setProfile]=useState<Profile|null>(null)
  const [authority,setAuthority]=useState("")
  const [target,setTarget]=useState("")
  const [role,setRole]=useState("PRODUCER")
  const [binding,setBinding]=useState("")
  const [expected,setExpected]=useState("0")
  const [confirmed,setConfirmed]=useState(false)
  const [selected,setSelected]=useState<Entry|null>(null)
  const [evidence,setEvidence]=useState<Receipt|null>(null)
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState("")
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(note="Disconnected. Administration records cleared."){
    pending.current?.abort();pending.current=null;setInput("");setToken("");setRecords([]);setProfile(null);setAuthority("");setTarget("");setRole("PRODUCER");setBinding("");setExpected("0");setConfirmed(false);setSelected(null);setEvidence(null);setBusy(false);setMessage(note)
  }
  async function run(fn:(signal:AbortSignal)=>Promise<void>,mutation=false){
    if(pending.current)return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("");setEvidence(null)
    try{await fn(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof Denied&&(error.status===401||error.status===403)){disconnect("Access denied or authority revoked. Administration records cleared.");return}
      disconnect(mutation?"Operation result unconfirmed. Reconnect and recover the recorded request or receipt before resubmitting.":"Administration service unavailable or response invalid. No operation performed.")
    }finally{
      if(!controller.signal.aborted){pending.current=null;setBusy(false)}
    }
  }
  async function reload(key:string,signal:AbortSignal){
    const rows=list(await get(key,"/api/v1/identity/requests",signal))
    if(signal.aborted)return
    setRecords(rows.requests);setProfile(rows);setAuthority("");setSelected(null);setConfirmed(false);setEvidence(null);setToken(key);setInput("")
  }
  useEffect(()=>{
    if(!profile?.mutation_enabled)return
    const timeout=window.setTimeout(()=>disconnect("Session expired. Administration records cleared."),Math.max(0,profile.session_expires!*1000-Date.now()))
    return ()=>window.clearTimeout(timeout)
  },[profile])
  const governed=profile?.mutation_enabled===true
  const grant=authority===""?undefined:profile?.creation_authorities?.[Number(authority)]
  const canCreate=governed&&!!grant&&/^[a-z0-9-]{1,40}$/.test(target)&&
    (grant.action==="INVITE"?digest(binding):/^\d+$/.test(expected)&&epoch(Number(expected))&&Number(expected)<2147483647)
  async function create(signal:AbortSignal){
    if(!canCreate||!grant)return
    const body:Record<string,unknown>={action:grant.action,target_id:target,authority_ref:grant.authority_ref}
    if(grant.action==="INVITE"){body.target_role=role;body.identity_binding=binding}
    else body.expected_epoch=Number(expected)
    const result=await get(token,"/api/v1/identity/requests",signal,body) as {id:string;request_digest:string;state:string;production_authorized:boolean}
    if(!id(result.id)||!digest(result.request_digest)||result.state!=="PENDING"||result.production_authorized!==false)throw new Error("Unexpected request")
    setTarget("");setBinding("");await reload(token,signal);setMessage("Request recorded. Independent approval is required.")
  }
  async function mutate(entry:Entry,operation:"approval"|"execution",signal:AbortSignal){
    if(!governed||!confirmed||!digest(entry.request_digest)||
       (operation==="approval"?entry.state!=="PENDING"||entry.can_approve!==true:entry.state!=="APPROVED"||entry.can_execute!==true))return
    const result=await get(token,"/api/v1/identity/requests/"+encodeURIComponent(entry.id)+"/"+operation,signal,{request_digest:entry.request_digest}) as {id?:string;state:string;next_epoch?:number;production_authorized:boolean}
    if(result.production_authorized!==false||(operation==="approval"?(result.id!==entry.id||result.state!=="APPROVED"):(result.state!=="EXECUTED"||!epoch(result.next_epoch))))throw new Error("Unexpected result")
    await reload(token,signal);setMessage(operation==="approval"?"Independent approval recorded. Execution remains separate.":"Execution recorded. Recover the historical receipt.")
  }
  return <main className="aranya-shell"><section className="aranya-world">
    <div className="topline"><span>ARANYA</span><span className="status">Production HOLD</span></div>
    <div className="welcome"><p className="kicker">NATURE-BASED ECONOMY / GOVERNED ACCESS</p>
      <a className="domain-back" href="/economy">Return to economy workspace</a>
      <h1>Stakeholder administration</h1><p>Review authorized lifecycle requests and recover historical execution receipts.</p>
    </div>
    <section className="walk-panel" aria-label="Administration qualification">
      <div className="walk-label">{governed?"GOVERNED IDENTITY LAB":"READ-ONLY QUALIFICATION CANDIDATE"}</div>
      <p>{governed?"Synthetic qualification only. Trusted proof and independent approval required. Enrollment creates an inactive account; activation is separate.":"Separate administration credentials are required. Registration, approval and execution are not available in this workspace."} The production administration service is not enabled.</p>
    </section>
    {!token?<form className="walk-panel" onSubmit={e=>{e.preventDefault();if(input.trim())void run(signal=>reload(input.trim(),signal))}}>
      <label htmlFor="identity-token">Administration access token</label>
      <div className="ask-row"><input id="identity-token" type="password" autoComplete="off" maxLength={8192} value={input} disabled={busy} onChange={e=>setInput(e.target.value)}/>
      <button disabled={busy||!input.trim()}>Connect administration</button></div>
      <p>Tokens are kept in page memory only. No offline records or automatic retries.</p>
    </form>:<section className="walk-panel" aria-label="Authorized administration requests">
      <div className="walk-actions"><button disabled={busy} onClick={()=>void run(signal=>reload(token,signal))}>Refresh requests</button><button onClick={()=>disconnect()}>Disconnect administration</button></div>
      <div className="identity-counts">{["PENDING","APPROVED","EXECUTED","EXPIRED"].map(state=><div className="journey-card" key={state}><strong>{records.filter(r=>r.state===state).length}</strong><span>{state} · returned records</span></div>)}</div>
      {governed&&<section className="journey-card" aria-label="Create governed request">
        <h2>Create governed request</h2>
        <label>Authority<select aria-label="Request authority" disabled={busy} value={authority} onChange={e=>{setAuthority(e.target.value);setBinding("");setTarget("")}}>
          <option value="">Choose current authority</option>{profile?.creation_authorities?.map((a,i)=><option value={i} key={i}>{a.action} · {a.authority_ref}</option>)}</select></label>
        <label>Target identifier<input aria-label="Target identifier" value={target} disabled={busy} maxLength={40} onChange={e=>setTarget(e.target.value)}/></label>
        {grant?.action==="INVITE"?<><label>Stakeholder role<select aria-label="Stakeholder role" value={role} disabled={busy} onChange={e=>setRole(e.target.value)}>
          {["PRODUCER","FPO","AGGREGATOR","PROCESSOR","BUYER","TRANSPORTER","WAREHOUSE","RESEARCH"].map(r=><option key={r}>{r}</option>)}</select></label>
          <label>Opaque identity binding<input aria-label="Identity binding" value={binding} disabled={busy} maxLength={64} onChange={e=>setBinding(e.target.value)}/></label>
          <p>The binding is not proof. A separate trusted verifier must register valid evidence.</p></>:<label>Expected current epoch<input aria-label="Expected current epoch" value={expected} disabled={busy} onChange={e=>setExpected(e.target.value)}/></label>}
        <button className="economy-action" disabled={busy||!canCreate} onClick={()=>void run(create,true)}>Create lifecycle request</button>
      </section>}
      <h2>Administration requests</h2>
      <p>Up to 100 authorized records. Counts reflect only the returned page.</p>
      {records.length===0?<p>No authorized requests returned.</p>:<div className="identity-requests">
        {records.map(row=><button key={row.id} className="journey-card identity-request" disabled={busy} aria-pressed={selected?.id===row.id} onClick={()=>{setSelected(row);setEvidence(null);setConfirmed(false)}}>
          <b>{row.action} · {row.state}</b><span>Target: {row.target_id}</span><span>Request: {row.id}</span>
        </button>)}
      </div>}
      {selected&&<section className="journey-card" aria-label="Selected administration request">
        <h3>{selected.action} · {selected.state}</h3><span>Target: {selected.target_id}</span><span>Request: {selected.id}</span>
        <span>Created: {selected.created_at}</span><span>Expires: {selected.expires_at}</span>
        {governed&&<><span>Authority: {selected.authority_ref}</span>
          {selected.action==="INVITE"?<><span>Requested role: {selected.target_role}</span><span>Opaque identity binding: {selected.identity_binding}</span></>:<span>Expected epoch: {selected.expected_epoch}</span>}
          <span>Request digest: {selected.request_digest}</span>
          <label><input type="checkbox" checked={confirmed} disabled={busy||!(selected.can_approve||selected.can_execute)} onChange={e=>setConfirmed(e.target.checked)}/> I reviewed this exact request and its digest.</label>
          <button disabled={busy||!confirmed||selected.state!=="PENDING"||selected.can_approve!==true} onClick={()=>void run(signal=>mutate(selected,"approval",signal),true)}>Approve independently</button>
          <button disabled={busy||!confirmed||selected.state!=="APPROVED"||selected.can_execute!==true} onClick={()=>void run(signal=>mutate(selected,"execution",signal),true)}>Execute approved request</button>
        </>}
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
    {process.env.NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB==="true"&&<ReviewerGrants/>}
    <div className="walk-panel" role="status" aria-live="polite">{busy?"Loading authorized records…":message||(governed?"Governed synthetic operations only.":"No administrative mutation enabled.")}</div>
  </section></main>
}
