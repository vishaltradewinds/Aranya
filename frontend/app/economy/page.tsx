"use client"

import { useEffect, useRef, useState } from "react"

const paths = [
  { key: "have", icon: "🌿", title: "Mere paas hai", text: "Resource or produce" },
  { key: "need", icon: "🔎", title: "Mujhe chahiye", text: "Buyer, material or service" },
  { key: "can", icon: "🛠️", title: "Main kar sakta hoon", text: "Capability or capacity" },
  { key: "connect", icon: "🤝", title: "Mujhe judna hai", text: "People or networks" },
] as const
type Intent = typeof paths[number]["key"]
type Identity = {user_id:string;organization_id:string;role:string}
type Session = {token:string;identity:Identity}
type Journey = {id:string;stakeholder_id?:string;journey_key:string;state:string;intent_type:string;next_action:string}
type Task = {id:string;journey_id:string;title:string;state:string;evidence_required:string[]}
type Evidence = {id:string;task_id:string;content_hash:string;storage_status:string}
type Claim = {id:string;task_id:string;state:string;manifest_digest:string}
type ReviewItem = {id:string;type:string;sha256:string;bytes:number}
type Review = {outcome_id:string;task_id:string;state:string;outcome_type:string;notes:string|null;expected_digest:string;manifest_digest:string;manifest:{version:number;task_id:string;items:ReviewItem[];required_types:string[]}|null}
type Receipt = {kind:string;receipt_state:string;outcome_id:string;task_id:string;reviewer_id:string;reviewer_org_id:string;outcome_digest:string;physical_outcome_verified:boolean;payable:boolean;note:string;recorded_at:string}
type Advisory = {advisory_only:boolean;ai:{reply?:string;available?:boolean};journey:{key:string;next_action:string;questions:string[]}}
class RequestError extends Error {
  constructor(readonly status:number){super("Request denied or unavailable (HTTP "+status+")")}
}
const api=process.env.NEXT_PUBLIC_ARANYA_API_URL || "http://localhost:8000"
async function request(token:string,path:string,signal:AbortSignal,body?:object|FormData):Promise<Response>{
  const url=new URL(api)
  const loopback=["localhost","127.0.0.1","[::1]"].includes(url.hostname)
  if(!(url.protocol==="https:"||(loopback&&url.protocol==="http:"))||url.username||url.password||url.search||url.hash||url.pathname!=="/")
    throw new Error("API must use HTTPS or loopback")
  const multipart=body instanceof FormData
  const response=await fetch(url.origin+path,{method:body?"POST":"GET",
    headers:{Authorization:"Bearer "+token,...(body&&!multipart?{"Content-Type":"application/json"}:{})},
    body:body?(multipart?body:JSON.stringify(body)):undefined,cache:"no-store",redirect:"error",credentials:"omit",signal})
  if(!response.ok)throw new RequestError(response.status)
  return response
}
async function call<T>(token:string,path:string,signal:AbortSignal,body?:object|FormData):Promise<T>{
  return (await request(token,path,signal,body)).json() as Promise<T>
}
const idPath=(id:string)=>encodeURIComponent(id)
function validId(value:unknown,prefix:string):value is string{
  return typeof value==="string"&&new RegExp("^"+prefix+"-[A-F0-9]{12}$").test(value)
}

const isDigest=(value:unknown):value is string=>typeof value==="string"&&/^[0-9a-f]{64}$/.test(value)
function validReview(r:Review,t:string,o:string){
  const m=r.manifest
  return r.task_id===t&&r.outcome_id===o&&["CLAIMED","DOCUMENTED"].includes(r.state)&&isDigest(r.expected_digest)&&isDigest(r.manifest_digest)&&
    m?.version===2&&m.task_id===t&&Array.isArray(m.items)&&m.items.length>=1&&m.items.length<=8&&
    new Set(m.items.map(i=>i.id)).size===m.items.length&&m.items.every(i=>validId(i.id,"AREO")&&
      ["PHOTO","DOCUMENT","NOTE","MEASUREMENT"].includes(i.type)&&isDigest(i.sha256)&&Number.isInteger(i.bytes)&&i.bytes>0&&i.bytes<=1048576)&&
    Array.isArray(m.required_types)&&m.required_types.every(t=>m.items.some(i=>i.type===t))
}
function DocumentaryWorkspace({session,disconnect}:{session:Session;disconnect:()=>void}){
  const [task,setTask]=useState("")
  const [outcome,setOutcome]=useState("")
  const [packet,setPacket]=useState<Review|null>(null)
  const [verified,setVerified]=useState<string[]>([])
  const [note,setNote]=useState("")
  const [confirmed,setConfirmed]=useState(false)
  const [receipt,setReceipt]=useState<Receipt|null>(null)
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function clear(){setPacket(null);setVerified([]);setNote("");setConfirmed(false);setReceipt(null)}
  async function perform(fn:(signal:AbortSignal)=>Promise<void>,mutation=false){
    if(pending.current)return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("")
    try{await fn(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof RequestError&&(error.status===401||error.status===403)){disconnect();return}
      clear()
      setMessage(error instanceof RequestError&&error.status<500?error.message:
        mutation?"Review not confirmed. Recover the recorded receipt before considering another submission.":"Review unavailable. Reload the exact packet.")
    }finally{if(!controller.signal.aborted){pending.current=null;setBusy(false)}}
  }
  const base="/api/v1/work/tasks/"+idPath(task)+"/outcomes/"+idPath(outcome)+"/review"
  const idsValid=validId(task,"ART")&&validId(outcome,"ARO")
  async function recover(signal:AbortSignal){
    const r=await call<Receipt>(session.token,base+"/receipt",signal)
    if(r.kind!=="documentary_review"||r.receipt_state!=="RECORDED"||r.task_id!==task||r.outcome_id!==outcome||
      r.reviewer_id!==session.identity.user_id||r.reviewer_org_id!==session.identity.organization_id||
      !isDigest(r.outcome_digest)||r.physical_outcome_verified!==false||r.payable!==false)throw new Error("Unexpected receipt")
    setReceipt(r)
  }
  return <div className="walk-panel" aria-label="Independent documentary review">
    <div className="walk-label">INDEPENDENT DOCUMENTARY REVIEW</div>
    <p>{session.identity.user_id} · {session.identity.organization_id} · {session.identity.role}</p>
    <button className="economy-action" onClick={disconnect}>Disconnect and clear workspace</button>
    <p>Use the exact task and outcome identifiers provided through an authorized review assignment. The server checks the current independent grant. No physical certification or payment approval.</p>
    <div className="ask-row"><input aria-label="Review task identifier" value={task} disabled={busy} onChange={e=>{clear();setTask(e.target.value.trim())}}/>
      <input aria-label="Review outcome identifier" value={outcome} disabled={busy} onChange={e=>{clear();setOutcome(e.target.value.trim())}}/></div>
    <div className="walk-actions"><button disabled={busy||!idsValid} onClick={()=>void perform(async signal=>{
      clear();const r=await call<Review>(session.token,base,signal)
      if(!validReview(r,task,outcome))throw new Error("Unsupported or invalid manifest")
      setPacket(r)
    })}>Inspect submitted outcome</button>
    <button disabled={busy||!idsValid} onClick={()=>void perform(async signal=>{clear();await recover(signal)})}>Recover documentary receipt</button></div>
    {packet&&<div className="journey-card">
      <b>{packet.state} · {packet.outcome_type}</b><span>{packet.notes}</span>
      <span>Exact claim digest: {packet.expected_digest}</span><span>Manifest digest: {packet.manifest_digest}</span>
      {packet.manifest!.items.map(item=><div key={item.id}>
        <span>{item.type} · {item.id} · {item.bytes} bytes · SHA-256 {item.sha256}</span>
        <button className="economy-action" disabled={busy} onClick={()=>void perform(async signal=>{
          const response=await request(session.token,"/api/v1/work/tasks/"+idPath(task)+"/evidence/"+idPath(item.id),signal)
          const bytes=await response.arrayBuffer()
          if(bytes.byteLength!==item.bytes)throw new Error("Evidence length mismatch")
          const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("")
          if(hash!==item.sha256||signal.aborted)throw new Error("Evidence hash mismatch")
          const url=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}))
          const a=document.createElement("a");a.href=url;a.download=item.id+".bin";a.click();URL.revokeObjectURL(url)
          setVerified(previous=>Array.from(new Set([...previous,item.id])))
        })}>{verified.includes(item.id)?"Download again":"Verify bytes and download"}</button>
      </div>)}
      {packet.state==="CLAIMED"&&<>
        <label>Documentary review note<textarea aria-label="Documentary review note" maxLength={1000} value={note} disabled={busy} onChange={e=>{setNote(e.target.value);setConfirmed(false)}}/></label>
        <label><input type="checkbox" checked={confirmed} disabled={busy||verified.length!==packet.manifest!.items.length} onChange={e=>setConfirmed(e.target.checked)}/> I examined every submitted evidence object and understand this is documentary review only.</label>
        <button className="economy-action" disabled={busy||!confirmed||!note.trim()||verified.length!==packet.manifest!.items.length} onClick={()=>void perform(async signal=>{
          const r=await call<{outcome_id:string;state:string;outcome_digest:string;physical_outcome_verified:boolean;payable:boolean}>(session.token,base,signal,{note:note.trim(),expected_digest:packet.expected_digest})
          if(r.outcome_id!==outcome||r.state!=="DOCUMENTED"||r.outcome_digest!==packet.expected_digest||r.physical_outcome_verified!==false||r.payable!==false)throw new Error("Unexpected review result")
          clear();await recover(signal)
        },true)}>Record documentary review</button>
      </>}
    </div>}
    {receipt&&<div className="journey-card"><b>Documentary receipt recorded</b><span>{receipt.outcome_id} · {receipt.recorded_at}</span><span>{receipt.note}</span><span>Digest: {receipt.outcome_digest}</span><strong>Physical outcome not verified · Not payable</strong></div>}
    <p role="status">{busy?"Request in progress":message}</p>
  </div>
}

function EconomyWorkspace({session,disconnect}:{session:Session;disconnect:()=>void}){
  const [selected,setSelected]=useState<Intent|null>(null)
  const [input,setInput]=useState("")
  const [reply,setReply]=useState<Advisory|null>(null)
  const [journey,setJourney]=useState<Journey|null>(null)
  const [journeyId,setJourneyId]=useState("")
  const [task,setTask]=useState<Task|null>(null)
  const [taskId,setTaskId]=useState("")
  const [title,setTitle]=useState("")
  const [evidence,setEvidence]=useState<Evidence|null>(null)
  const [file,setFile]=useState<File|null>(null)
  const [claim,setClaim]=useState<Claim|null>(null)
  const [claimNote,setClaimNote]=useState("")
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const [listening,setListening]=useState(false)
  const active=useRef<AbortController|null>(null)
  const voice=useRef<any>(null)
  useEffect(()=>()=>{active.current?.abort();voice.current?.abort()},[])
  async function perform(action:(signal:AbortSignal)=>Promise<void>,mutation=false){
    if(active.current)return
    const controller=new AbortController()
    active.current=controller;setBusy(true);setMessage("")
    try{await action(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof RequestError&&(error.status===401||error.status===403)){disconnect();return}
      setMessage(error instanceof RequestError&&error.status<500?error.message:
        mutation?"Request not confirmed. Do not resubmit automatically; recover using the recorded identifier or contact the operator.":"Request unavailable. Nothing has been queued for synchronization.")
    }finally{if(!controller.signal.aborted){active.current=null;setBusy(false)}}
  }
  function setJourneyRecord(j:Journey){
    if(!validId(j.id,"ARJ")||j.stakeholder_id!==undefined&&j.stakeholder_id!==session.identity.user_id)throw new Error("Unexpected journey")
    setJourney(j);setJourneyId(j.id);setTask(null);setTaskId("");setEvidence(null);setFile(null);setClaim(null);setClaimNote("")
  }
  function setTaskRecord(t:Task){
    if(!journey||!validId(t.id,"ART")||t.journey_id!==journey.id)throw new Error("Unexpected task")
    setTask(t);setTaskId(t.id);setEvidence(null);setFile(null);setClaim(null);setClaimNote("")
  }
  function speak(){
    const Speech=(window as any).SpeechRecognition||(window as any).webkitSpeechRecognition
    if(!Speech){setMessage("Voice unavailable. Type instead.");return}
    if(listening){voice.current?.stop();return}
    const r=new Speech();r.lang="hi-IN";r.interimResults=false
    r.onstart=()=>setListening(true);r.onend=()=>setListening(false);r.onerror=()=>setListening(false)
    r.onresult=(e:any)=>{setInput(String(e.results?.[0]?.[0]?.transcript||"").slice(0,4000));setReply(null)}
    voice.current=r;r.start()
  }
  const context={selected_intent:selected}
  const nextState=task?.state==="OPEN"?"ACCEPTED":task?.state==="ACCEPTED"?"IN_PROGRESS":null
  return <>
    <div className="walk-panel">
      <div className="walk-label">AUTHORIZED COMMERCIAL WORKSPACE</div>
      <p>{session.identity.user_id} · {session.identity.organization_id} · {session.identity.role}</p>
      <button className="economy-action" onClick={disconnect}>Disconnect and clear workspace</button>
      <p>Existing account token only. No public sign-up, physical verification or settlement authorization.</p>
    </div>
    <div className="intent-grid">{paths.map(item=><button key={item.key} disabled={busy} className={selected===item.key?"intent selected":"intent"} onClick={()=>{setSelected(item.key);setReply(null)}}><span className="intent-icon">{item.icon}</span><strong>{item.title}</strong><small>{item.text}</small></button>)}</div>
    <div className="walk-panel" aria-label="Intent and journey">
      <div className="walk-label">1 · YOUR INTENT</div>
      <div className="ask-row"><input aria-label="Tell ARANYA what you need" maxLength={4000} disabled={busy} value={input} onChange={e=>{setInput(e.target.value);setReply(null)}} placeholder="Apni baat likhiye..."/>
        <button disabled={busy} onClick={speak}>{listening?"Stop listening":"Boliye"}</button>
        <button disabled={busy||!input.trim()} onClick={()=>void perform(async signal=>{
          const data=await call<Advisory>(session.token,"/api/v1/ai/understand",signal,{message:input,context})
          if(data.advisory_only!==true)throw new Error("Unexpected advisory")
          setReply(data)
        })}>Ask ARANYA</button></div>
      <p>Voice recognition may use your browser provider. AI advice does not create work automatically.</p>
      {reply&&<div className="journey-card"><b>Advisory only</b><span>{reply.ai?.reply||reply.journey?.next_action||"Review your intent."}</span></div>}
      <button className="economy-action" disabled={busy||!input.trim()||!!journey} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys",signal,{message:input,context})),true)}>Create journey</button>
      <div className="ask-row"><input aria-label="Existing journey identifier" value={journeyId} disabled={busy} onChange={e=>setJourneyId(e.target.value.trim())}/><button disabled={busy||!validId(journeyId,"ARJ")} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys/"+idPath(journeyId),signal)))}>Open journey</button></div>
      {journey&&<div className="journey-card"><b>{journey.id}</b><span>{journey.journey_key} · {journey.state}</span><span>{journey.next_action}</span>
        {journey.state==="INTENT_IDENTIFIED"&&<button className="economy-action" disabled={busy||journey.intent_type==="UNKNOWN"} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys/"+idPath(journey.id)+"/advance",signal,{state:"INTENT_CONFIRMED",next_action:"plan_work"})),true)}>Confirm intent</button>}</div>}
    </div>
    {journey?.state==="INTENT_CONFIRMED"&&<div className="walk-panel" aria-label="Task workspace">
      <div className="walk-label">2 · PLAN AND EXECUTE WORK</div>
      <div className="ask-row"><input aria-label="Task title" maxLength={200} value={title} disabled={busy} onChange={e=>setTitle(e.target.value)}/><button disabled={busy||title.trim().length<2||!!task} onClick={()=>void perform(async signal=>setTaskRecord(await call<Task>(session.token,"/api/v1/work/tasks",signal,{journey_id:journey.id,task_type:"SERVICE",title:title.trim(),evidence_required:["PHOTO"]})),true)}>Create photo-evidence task</button></div>
      <div className="ask-row"><input aria-label="Existing task identifier" value={taskId} disabled={busy} onChange={e=>setTaskId(e.target.value.trim())}/><button disabled={busy||!validId(taskId,"ART")} onClick={()=>void perform(async signal=>setTaskRecord(await call<Task>(session.token,"/api/v1/work/tasks/"+idPath(taskId),signal)))}>Open task</button></div>
      {task&&<div className="journey-card"><b>{task.id} · {task.title}</b><span>{task.state}</span>
        {nextState&&<button className="economy-action" disabled={busy} onClick={()=>void perform(async signal=>{const t=await call<Task>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/state",signal,{state:nextState});if(t.id!==task.id||t.state!==nextState)throw new Error("Unexpected task state");setTaskRecord(t)},true)}>{nextState==="ACCEPTED"?"Accept work":"Start work"}</button>}
        {["IN_PROGRESS","EVIDENCE_PENDING"].includes(task.state)&&<><label>Task photo (maximum 1 MiB)<input aria-label="Task photo" type="file" accept="image/*" capture="environment" disabled={busy} onChange={e=>{setFile(e.target.files?.[0]||null);setEvidence(null)}}/></label>
        <button className="economy-action" disabled={busy||!file||file.size<1||file.size>1048576} onClick={()=>void perform(async signal=>{
          if(!file)return;const form=new FormData();form.append("file",file)
          const e=await call<Evidence>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/evidence?evidence_type=PHOTO",signal,form)
          if(e.task_id!==task.id||!validId(e.id,"AREO")||e.storage_status!=="DB_STORED"||!/^[a-f0-9]{64}$/.test(e.content_hash))throw new Error("Unexpected evidence")
          setEvidence(e);setFile(null)
        },true)}>Upload to this task</button>
        {evidence&&<span>Stored evidence: {evidence.id} · SHA-256 {evidence.content_hash}. Physical verification pending.</span>}
        {evidence&&!claim&&task.evidence_required.length===1&&task.evidence_required[0]==="PHOTO"&&<>
          <label>Outcome claim note<textarea aria-label="Outcome claim note" maxLength={1000} disabled={busy} value={claimNote} onChange={e=>setClaimNote(e.target.value)}/></label>
          <button className="economy-action" disabled={busy||!claimNote.trim()} onClick={()=>void perform(async signal=>{
            const c=await call<Claim>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/outcomes",signal,
              {outcome_type:"SERVICE",notes:claimNote.trim(),evidence_ids:[evidence.id]})
            if(!validId(c.id,"ARO")||c.task_id!==task.id||c.state!=="CLAIMED"||!isDigest(c.manifest_digest))throw new Error("Unexpected claim")
            setClaim(c);setTask({...task,state:"EVIDENCE_PENDING"})
          },true)}>Submit outcome claim</button>
        </>}
        {claim&&<div className="journey-card"><b>Outcome claimed: {claim.id}</b><span>Manifest digest: {claim.manifest_digest}</span><span>Provide the task and outcome identifiers through an authorized independent review assignment. No payment or physical verification.</span></div>}
        </>}
      </div>}
    </div>}
    <div className="walk-panel" role="status" aria-live="polite">{busy?"Request in progress":message||"No automatic retry, offline upload or settlement."}</div>
  </>
}

export default function EconomyHome(){
  const [token,setToken]=useState("")
  const [session,setSession]=useState<Session|null>(null)
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(){pending.current?.abort();pending.current=null;setSession(null);setToken("");setBusy(false);setMessage("Disconnected. Workspace data cleared.")}
  async function connect(){
    if(pending.current||!token.trim())return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("")
    try{
      const identity=await call<Identity>(token.trim(),"/api/v1/ai/session",controller.signal)
      if(!identity.user_id||!identity.organization_id||!identity.role||identity.role.startsWith("FOREST_"))throw new Error("Invalid identity")
      setSession({token:token.trim(),identity});setToken("")
    }catch{if(!controller.signal.aborted){setToken("");setMessage("Connection denied or unavailable. Use an existing authorized commercial access token.")}}
    finally{if(!controller.signal.aborted){pending.current=null;setBusy(false)}}
  }
  return <main className="aranya-shell" data-economy-session={session?"connected":"disconnected"}><section className="aranya-world">
    <div className="topline"><span>ARANYA</span><span className="status">Pilot workspace · production HOLD</span></div>
    <div className="welcome"><p className="kicker">ARANYA / NATURE-BASED ECONOMY</p><a className="domain-back" href="/">All ARANYA workspaces</a><h1>Jungle se baat karo.</h1><p>Apni baat apne tareeke se batao. Real work, evidence and authorized decisions.</p></div>
    {session?(session.identity.role==="COMPLIANCE"?<DocumentaryWorkspace session={session} disconnect={disconnect}/>:<EconomyWorkspace session={session} disconnect={disconnect}/>):<form className="walk-panel" onSubmit={e=>{e.preventDefault();void connect()}}>
      <div className="walk-label">AUTHORIZED ACCESS</div><p>Use a token provided by an authorized operator. Tokens remain in page memory only.</p>
      <div className="ask-row"><input aria-label="Commercial access token" type="password" autoComplete="off" maxLength={8192} value={token} disabled={busy} onChange={e=>setToken(e.target.value)}/><button disabled={busy||!token.trim()}>Connect</button></div>
      <p role="status">{message}</p><p>Offline synchronization is not qualified. Existing local drafts are not opened or transmitted.</p>
    </form>}
    <div className="principle"><b>WALK THE ARANYA</b><span>Evidence is not proof of physical outcome or payment authority.</span></div>
  </section></main>
}
