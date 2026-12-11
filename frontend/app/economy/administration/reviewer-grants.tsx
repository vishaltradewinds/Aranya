"use client"
import {useEffect,useRef,useState} from "react"

type Receipt={request_id:string;request_digest:string;before_version:number;before_digest:string;after_version:number;after_digest:string;executed_at:string}
type Row={id:string;task_id:string;reviewer_id:string;action:"ISSUE"|"REVOKE";authority_ref:string;expected_version:number;expected_grant_digest:string;request_digest:string;created_at:string;expires_at:string;state:"PENDING"|"APPROVED"|"EXECUTED"|"EXPIRED";receipt:Receipt|null}
type Option={task_id:string;reviewer_id:string;action:"ISSUE"|"REVOKE";authority_ref:string;expected_version:number;expected_grant_digest:string}
type Action={id:string;request_digest:string;can_approve:boolean;can_execute:boolean}
type Capability={access_profile:"REVIEW_GRANT_CAPABILITY_LAB";production_authorized:false;mutation_enabled:false;session_expires:number;creation_options:Option[];request_actions:Action[]}
type Profile={access_profile:"REVIEW_GRANT_READ_LAB"|"REVIEW_GRANT_GOVERNED_LAB";production_authorized:false;mutation_enabled:boolean;session_expires:number;requests:Row[];capability?:Capability}
type History={access_profile:"REVIEW_GRANT_HISTORY_LAB";task_id:string;documentary_receipts:number;linked_receipts:number;unlinked_receipts:number;exact_structural_bindings:number;inconsistent_bindings:number;linked_current_grant_inactive:number;linked_newer_current_version:number;mutation_enabled:false;historical_authority_verified:false;legacy_backfill_authorized:false;production_authorized:false}
const API=process.env.NEXT_PUBLIC_ARANYA_API_URL||"http://localhost:8000"
const id=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9_-]{1,40}$/.test(v)
const digest=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const version=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=2147483647
const date=(v:unknown):v is string=>typeof v==="string"&&v.length<=64&&Number.isFinite(Date.parse(v))
function validate(value:unknown):Profile{
  const p=value as Profile
  if(!p||p.production_authorized!==false||
     !((p.access_profile==="REVIEW_GRANT_READ_LAB"&&p.mutation_enabled===false)||(p.access_profile==="REVIEW_GRANT_GOVERNED_LAB"&&p.mutation_enabled===true))||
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
  if(p.mutation_enabled){
    const c=p.capability
    if(!c||c.access_profile!=="REVIEW_GRANT_CAPABILITY_LAB"||c.production_authorized!==false||c.mutation_enabled!==false||c.session_expires!==p.session_expires||
       !Array.isArray(c.creation_options)||c.creation_options.length>100||!Array.isArray(c.request_actions)||c.request_actions.length!==p.requests.length||
       new Set(c.request_actions.map(x=>x?.id)).size!==p.requests.length)throw new Error("Invalid grant capabilities")
    for(const o of c.creation_options){
      if(!o||!id(o.task_id)||!id(o.reviewer_id)||!["ISSUE","REVOKE"].includes(o.action)||typeof o.authority_ref!=="string"||!o.authority_ref.trim()||o.authority_ref.length>500||
         !version(o.expected_version)||o.expected_version===2147483647||!digest(o.expected_grant_digest))throw new Error("Invalid grant creation option")
    }
    for(const a of c.request_actions){
      const r=p.requests.find(x=>x.id===a?.id)
      if(!r||a.request_digest!==r.request_digest||typeof a.can_approve!=="boolean"||typeof a.can_execute!=="boolean"||
         (a.can_approve&&r.state!=="PENDING")||(a.can_execute&&r.state!=="APPROVED")||(a.can_approve&&a.can_execute))throw new Error("Invalid grant action")
    }
  }else if(p.capability!==undefined)throw new Error("Unexpected grant capabilities")
  return p
}
function validateHistory(value:unknown,task:string):History{
  const h=value as History
  const counts=["documentary_receipts","linked_receipts","unlinked_receipts","exact_structural_bindings","inconsistent_bindings","linked_current_grant_inactive","linked_newer_current_version"] as const
  const flags=["mutation_enabled","historical_authority_verified","legacy_backfill_authorized","production_authorized"] as const
  if(!h||h.access_profile!=="REVIEW_GRANT_HISTORY_LAB"||h.task_id!==task||
     Object.keys(h).length!==counts.length+flags.length+2||flags.some(k=>h[k]!==false)||
     counts.some(k=>!Number.isSafeInteger(h[k])||h[k]<0)||
     h.linked_receipts+h.unlinked_receipts!==h.documentary_receipts||
     h.exact_structural_bindings+h.inconsistent_bindings!==h.linked_receipts||
     h.linked_current_grant_inactive>h.linked_receipts||h.linked_newer_current_version>h.linked_receipts)throw new Error("Invalid history")
  return h
}
async function request(token:string,signal:AbortSignal,path="",body?:Record<string,unknown>,historyTask?:string){
  const u=new URL(API)
  if(!(u.protocol==="https:"||(u.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(u.hostname)))||u.username||u.password||u.search||u.hash||u.pathname!=="/")throw new Error("Untrusted API")
  if(historyTask!==undefined&&(!id(historyTask)||body||path))throw new Error("Invalid history request")
  const endpoint=historyTask===undefined?"/requests"+path:"/history/"+encodeURIComponent(historyTask)
  const response=await fetch(u.origin+"/api/v1/reviewer-grants"+endpoint,{headers:{Authorization:"Bearer "+token,...(body?{"Content-Type":"application/json"}:{})},method:body?"POST":"GET",body:body?JSON.stringify(body):undefined,signal,cache:"no-store",redirect:"error",credentials:"omit"})
  if(response.status===401||response.status===403)throw new Error("Access denied")
  if(!response.ok)throw new Error("Unavailable")
  return response.json()
}
export default function ReviewerGrants(){
  const [input,setInput]=useState("")
  const [token,setToken]=useState("")
  const [profile,setProfile]=useState<Profile|null>(null)
  const [selected,setSelected]=useState<Row|null>(null)
  const [history,setHistory]=useState<History|null>(null)
  const [busy,setBusy]=useState(false)
  const [choice,setChoice]=useState("")
  const [confirmed,setConfirmed]=useState(false)
  const [message,setMessage]=useState("")
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(note="Reviewer grant records cleared."){
    pending.current?.abort();pending.current=null;setInput("");setToken("");setProfile(null);setSelected(null);setHistory(null);setChoice("");setConfirmed(false);setBusy(false);setMessage(note)
  }
  useEffect(()=>{
    if(!profile)return
    const timer=window.setTimeout(()=>disconnect("Reviewer grant session expired."),Math.max(0,profile.session_expires*1000-Date.now()))
    return ()=>window.clearTimeout(timer)
  },[profile])
  async function load(key:string){
    if(pending.current||!key.trim())return
    const c=new AbortController();pending.current=c;setBusy(true);setMessage("");setSelected(null);setHistory(null);setChoice("");setConfirmed(false)
    try{
      const p=validate(await request(key,c.signal))
      if(!c.signal.aborted){setProfile(p);setToken(key);setInput("");setMessage("Authorized reviewer grant records loaded.")}
    }catch(e){
      if(!c.signal.aborted)disconnect(e instanceof Error&&e.message==="Access denied"?"Reviewer grant access denied. Records cleared.":"Reviewer grant service unavailable or response invalid. Records cleared.")
    }finally{if(!c.signal.aborted){pending.current=null;setBusy(false)}}
  }
  const governed=profile?.mutation_enabled===true
  const option=choice===""?undefined:profile?.capability?.creation_options[Number(choice)]
  const action=profile?.capability?.request_actions.find(x=>x.id===selected?.id&&x.request_digest===selected?.request_digest)
  async function loadHistory(){
    if(pending.current||!token||!profile||!selected||profile.session_expires<=Date.now()/1000)return
    const task=selected.task_id
    const c=new AbortController();pending.current=c;setBusy(true);setHistory(null);setConfirmed(false);setMessage("")
    try{
      const result=validateHistory(await request(token,c.signal,"",undefined,task),task)
      if(!c.signal.aborted){setHistory(result);setMessage("Authorized documentary history loaded.")}
    }catch(e){
      if(!c.signal.aborted)disconnect(e instanceof Error&&e.message==="Access denied"?"Reviewer grant access denied. Records cleared.":"Reviewer grant history unavailable or response invalid. Records cleared.")
    }finally{if(!c.signal.aborted){pending.current=null;setBusy(false)}}
  }
  async function mutate(operation:"create"|"approval"|"execute"){
    if(!governed||!confirmed||pending.current||!token||!profile||profile.session_expires<=Date.now()/1000)return
    if(operation==="create"?!option:!selected||!action||(operation==="approval"?!action.can_approve:!action.can_execute))return
    const c=new AbortController();pending.current=c;setBusy(true);setMessage("");setHistory(null);setConfirmed(false)
    try{
      const body=operation==="create"?{...option!}:{request_digest:selected!.request_digest}
      const path=operation==="create"?"":"/"+encodeURIComponent(selected!.id)+"/"+operation
      const result=await request(token,c.signal,path,body)
      if(!result||result.production_authorized!==false||!id(result.id)||
         (operation==="create"?result.state!=="PENDING"||!digest(result.request_digest):
          result.id!==selected!.id||(operation==="approval"?result.state!=="APPROVED":result.state!=="EXECUTED"||result.version!==selected!.expected_version+1)))throw new Error("Unconfirmed response")
      const next=validate(await request(token,c.signal))
      if(!next.mutation_enabled)throw new Error("Profile changed")
      const committed=next.requests.find(x=>x.id===result.id)
      if(!committed||(operation==="create"?(committed.request_digest!==result.request_digest||committed.task_id!==option!.task_id||committed.reviewer_id!==option!.reviewer_id||committed.action!==option!.action||committed.authority_ref!==option!.authority_ref||committed.expected_version!==option!.expected_version||committed.expected_grant_digest!==option!.expected_grant_digest):committed.request_digest!==selected!.request_digest)||
         committed.state!==result.state)throw new Error("Decision not confirmed")
      if(!c.signal.aborted){setProfile(next);setChoice("");setSelected(committed);setMessage("Grant decision recorded.")}
    }catch(e){
      if(!c.signal.aborted)disconnect("Grant operation unconfirmed or denied. Reconnect and recover the recorded decision before resubmitting.")
    }finally{if(!c.signal.aborted){pending.current=null;setBusy(false)}}
  }
  return <section className="walk-panel" aria-label="Reviewer grant administration">
    <h2>Reviewer grant administration</h2>
    <p>{governed?"GOVERNED GRANT QUALIFICATION · Synthetic laboratory only. Independent approval and exact grant confirmation required.":"READ-ONLY GRANT QUALIFICATION · Synthetic laboratory only. No reviewer grant mutation controls are enabled."}</p>
    {!profile?<form onSubmit={e=>{e.preventDefault();void load(input.trim())}}>
      <label htmlFor="grant-token">Reviewer grant access token</label>
      <div className="ask-row"><input id="grant-token" type="password" autoComplete="off" maxLength={8192} disabled={busy} value={input} onChange={e=>setInput(e.target.value)}/>
      <button disabled={busy||!input.trim()}>Connect reviewer grants</button></div>
    </form>:<>
      <div className="walk-actions"><button disabled={busy} onClick={()=>void load(token)}>Refresh reviewer grants</button><button onClick={()=>disconnect()}>Disconnect reviewer grants</button></div>
      <div className="identity-counts">{["PENDING","APPROVED","EXECUTED","EXPIRED"].map(state=><div className="journey-card" key={state}><strong>{profile.requests.filter(r=>r.state===state).length}</strong><span>{state} · returned grants</span></div>)}</div>
      {governed&&!!profile.capability?.creation_options.length&&<section className="journey-card" aria-label="Create reviewer grant">
        <label>Grant authority<select aria-label="Grant authority" value={choice} disabled={busy} onChange={e=>{setChoice(e.target.value);setSelected(null);setHistory(null);setConfirmed(false)}}>
          <option value="">Choose a current grant option</option>{profile.capability.creation_options.map((o,i)=><option key={i} value={i}>{o.action} · {o.task_id} · {o.reviewer_id}</option>)}
        </select></label>
        {option&&<><span>Authority: {option.authority_ref}</span><span>Expected version: {option.expected_version}</span><span>Expected grant digest: {option.expected_grant_digest}</span>
          <label><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> Confirm exact grant snapshot</label>
          <button disabled={busy||!confirmed} onClick={()=>void mutate("create")}>Create grant request</button></>}
      </section>}
      <p>Up to 100 authorized records. Historical decisions do not establish current reviewer authority.</p>
      {profile.requests.length===0?<p>No authorized reviewer grant requests returned.</p>:<div className="identity-requests">{profile.requests.map(r=><button key={r.id} className="journey-card identity-request" disabled={busy} aria-pressed={selected?.id===r.id} onClick={()=>{setSelected(r);setHistory(null);setChoice("");setConfirmed(false)}}><b>{r.action} · {r.state}</b><span>Task: {r.task_id}</span><span>Reviewer: {r.reviewer_id}</span></button>)}</div>}
      {selected&&<section className="journey-card identity-receipt" aria-label="Selected reviewer grant">
        <h3>{selected.action} · {selected.state}</h3><span>Request: {selected.id}</span><span>Task: {selected.task_id}</span><span>Reviewer: {selected.reviewer_id}</span>
        <span>Authority: {selected.authority_ref}</span><span>Expected version: {selected.expected_version}</span><span>Request digest: {selected.request_digest}</span>
        <span>Expected grant digest: {selected.expected_grant_digest}</span>
        {governed&&<><label><input type="checkbox" checked={confirmed} disabled={busy||!(action?.can_approve||action?.can_execute)} onChange={e=>setConfirmed(e.target.checked)}/> Confirm exact grant request digest</label>
          <button disabled={busy||!confirmed||!action?.can_approve} onClick={()=>void mutate("approval")}>Approve reviewer grant</button>
          <button disabled={busy||!confirmed||!action?.can_execute} onClick={()=>void mutate("execute")}>Execute reviewer grant</button></>}
        <button disabled={busy} onClick={()=>void loadHistory()}>Load documentary history</button>
        {history&&history.task_id===selected.task_id&&<section className="journey-card" aria-label="Documentary grant history">
          <h4>Documentary grant history</h4>
          <span>Documentary receipts: {history.documentary_receipts}</span>
          <span>Exact structural bindings: {history.exact_structural_bindings}</span>
          <span>Unlinked receipts: {history.unlinked_receipts}</span>
          <span>Inconsistent bindings: {history.inconsistent_bindings}</span>
          <span>Linked current grant inactive: {history.linked_current_grant_inactive}</span>
          <span>Linked newer current version: {history.linked_newer_current_version}</span>
          <p>Structural reconciliation only. Historical authority is not verified. No legacy backfill or production approval.</p>
        </section>}
        {selected.receipt&&<><h4>Historical grant receipt</h4><span>Grant version: {selected.receipt.before_version} → {selected.receipt.after_version}</span><span>Executed: {selected.receipt.executed_at}</span><span>Before digest: {selected.receipt.before_digest}</span><span>After digest: {selected.receipt.after_digest}</span></>}
      </section>}
    </>}
    <p aria-live="polite" aria-label="Reviewer grant status">{busy?"Loading reviewer grants…":message}</p>
  </section>
}
