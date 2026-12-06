"use client"
import {useEffect,useRef,useState} from "react"

type Receipt={request_id:string;request_digest:string;before_version:number;before_digest:string;after_version:number;after_digest:string;executed_at:string}
type Row={id:string;task_id:string;reviewer_id:string;action:"ISSUE"|"REVOKE";authority_ref:string;expected_version:number;expected_grant_digest:string;request_digest:string;created_at:string;expires_at:string;state:"PENDING"|"APPROVED"|"EXECUTED"|"EXPIRED";receipt:Receipt|null}
type Profile={access_profile:"REVIEW_GRANT_READ_LAB";production_authorized:false;mutation_enabled:false;session_expires:number;requests:Row[]}
const API=process.env.NEXT_PUBLIC_ARANYA_API_URL||"http://localhost:8000"
const id=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9_-]{1,40}$/.test(v)
const digest=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const version=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=2147483647
const date=(v:unknown):v is string=>typeof v==="string"&&v.length<=64&&Number.isFinite(Date.parse(v))
function validate(value:unknown):Profile{
  const p=value as Profile
  if(!p||p.access_profile!=="REVIEW_GRANT_READ_LAB"||p.production_authorized!==false||p.mutation_enabled!==false||
     !Number.isInteger(p.session_expires)||p.session_expires<=Date.now()/1000||p.session_expires>Date.now()/1000+300||
     !Array.isArray(p.requests)||p.requests.length>100||new Set(p.requests.map(r=>r?.id)).size!==p.requests.length)throw new Error("Invalid grant profile")
  for(const r of p.requests){
    if(!r||!id(r.id)||!id(r.task_id)||!id(r.reviewer_id)||!["ISSUE","REVOKE"].includes(r.action)||
       typeof r.authority_ref!=="string"||!r.authority_ref.trim()||r.authority_ref.length>500||
       !version(r.expected_version)||r.expected_version===2147483647||!digest(r.expected_grant_digest)||!digest(r.request_digest)||
       !date(r.created_at)||!date(r.expires_at)||!["PENDING","APPROVED","EXECUTED","EXPIRED"].includes(r.state))throw new Error("Invalid grant record")
    const x=r.receipt
    if(r.state==="EXECUTED"){
      if(!x||x.request_id!==r.id||x.request_digest!==r.request_digest||x.before_version!==r.expected_version||
         x.before_digest!==r.expected_grant_digest||!version(x.after_version)||x.after_version!==x.before_version+1||
         !digest(x.after_digest)||!date(x.executed_at))throw new Error("Invalid grant receipt")
    }else if(x!==null)throw new Error("Unexpected grant receipt")
  }
  return p
}
async function fetchProfile(token:string,signal:AbortSignal){
  const u=new URL(API)
  if(!(u.protocol==="https:"||(u.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(u.hostname)))||u.username||u.password||u.search||u.hash||u.pathname!=="/")throw new Error("Untrusted API")
  const response=await fetch(u.origin+"/api/v1/reviewer-grants/requests",{headers:{Authorization:"Bearer "+token},method:"GET",signal,cache:"no-store",redirect:"error",credentials:"omit"})
  if(response.status===401||response.status===403)throw new Error("Access denied")
  if(!response.ok)throw new Error("Unavailable")
  return validate(await response.json())
}
export default function ReviewerGrants(){
  const [input,setInput]=useState("")
  const [token,setToken]=useState("")
  const [profile,setProfile]=useState<Profile|null>(null)
  const [selected,setSelected]=useState<Row|null>(null)
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState("")
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(note="Reviewer grant records cleared."){
    pending.current?.abort();pending.current=null;setInput("");setToken("");setProfile(null);setSelected(null);setBusy(false);setMessage(note)
  }
  useEffect(()=>{
    if(!profile)return
    const timer=window.setTimeout(()=>disconnect("Reviewer grant session expired."),Math.max(0,profile.session_expires*1000-Date.now()))
    return ()=>window.clearTimeout(timer)
  },[profile])
  async function load(key:string){
    if(pending.current||!key.trim())return
    const c=new AbortController();pending.current=c;setBusy(true);setMessage("");setSelected(null)
    try{
      const p=await fetchProfile(key,c.signal)
      if(!c.signal.aborted){setProfile(p);setToken(key);setInput("");setMessage("Authorized reviewer grant records loaded.")}
    }catch(e){
      if(!c.signal.aborted)disconnect(e instanceof Error&&e.message==="Access denied"?"Reviewer grant access denied. Records cleared.":"Reviewer grant service unavailable or response invalid. Records cleared.")
    }finally{if(!c.signal.aborted){pending.current=null;setBusy(false)}}
  }
  return <section className="walk-panel" aria-label="Reviewer grant administration">
    <h2>Reviewer grant administration</h2>
    <p>READ-ONLY GRANT QUALIFICATION · Synthetic laboratory only. No reviewer grant mutation controls are enabled.</p>
    {!profile?<form onSubmit={e=>{e.preventDefault();void load(input.trim())}}>
      <label htmlFor="grant-token">Reviewer grant access token</label>
      <div className="ask-row"><input id="grant-token" type="password" autoComplete="off" maxLength={8192} disabled={busy} value={input} onChange={e=>setInput(e.target.value)}/>
      <button disabled={busy||!input.trim()}>Connect reviewer grants</button></div>
    </form>:<>
      <div className="walk-actions"><button disabled={busy} onClick={()=>void load(token)}>Refresh reviewer grants</button><button onClick={()=>disconnect()}>Disconnect reviewer grants</button></div>
      <div className="identity-counts">{["PENDING","APPROVED","EXECUTED","EXPIRED"].map(state=><div className="journey-card" key={state}><strong>{profile.requests.filter(r=>r.state===state).length}</strong><span>{state} · returned grants</span></div>)}</div>
      <p>Up to 100 authorized records. Historical decisions do not establish current reviewer authority.</p>
      {profile.requests.length===0?<p>No authorized reviewer grant requests returned.</p>:<div className="identity-requests">{profile.requests.map(r=><button key={r.id} className="journey-card identity-request" disabled={busy} aria-pressed={selected?.id===r.id} onClick={()=>setSelected(r)}><b>{r.action} · {r.state}</b><span>Task: {r.task_id}</span><span>Reviewer: {r.reviewer_id}</span></button>)}</div>}
      {selected&&<section className="journey-card identity-receipt" aria-label="Selected reviewer grant">
        <h3>{selected.action} · {selected.state}</h3><span>Request: {selected.id}</span><span>Task: {selected.task_id}</span><span>Reviewer: {selected.reviewer_id}</span>
        <span>Authority: {selected.authority_ref}</span><span>Expected version: {selected.expected_version}</span><span>Request digest: {selected.request_digest}</span>
        <span>Expected grant digest: {selected.expected_grant_digest}</span>
        {selected.receipt&&<><h4>Historical grant receipt</h4><span>Grant version: {selected.receipt.before_version} → {selected.receipt.after_version}</span><span>Executed: {selected.receipt.executed_at}</span><span>Before digest: {selected.receipt.before_digest}</span><span>After digest: {selected.receipt.after_digest}</span></>}
      </section>}
    </>}
    <p aria-live="polite" aria-label="Reviewer grant status">{busy?"Loading reviewer grants…":message}</p>
  </section>
}
