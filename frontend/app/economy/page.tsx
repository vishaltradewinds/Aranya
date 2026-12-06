"use client"

import { useEffect, useRef, useState } from "react"

const paths = [
  { key: "have", icon: "🌿", title: "Mere paas hai", text: "Resource or produce" },
  { key: "need", icon: "🔎", title: "Mujhe chahiye", text: "Buyer, material or service" },
  { key: "can", icon: "🛠️", title: "Main kar sakta hoon", text: "Capability or capacity" },
  { key: "connect", icon: "🤝", title: "Mujhe judna hai", text: "People or networks" },
] as const
type Intent = typeof paths[number]["key"]
type Operation="transition"|"review"|"handover"
type MutationScope={operation:Operation;object_id:string}
type Identity = {user_id:string;organization_id:string;role:string;access_profile?:"EPOCH_READ_ONLY"|"EPOCH_SCOPED_WRITE";mutation_enabled?:boolean;session_expires?:number;mutation_scope?:MutationScope}
type Session = {token:string;identity:Identity;readOnly:boolean}
function mayMutate(session:Session,operation:Operation,id:string){
  return !session.readOnly||(session.identity.access_profile==="EPOCH_SCOPED_WRITE"&&
    session.identity.mutation_enabled===true&&session.identity.mutation_scope?.operation===operation&&
    session.identity.mutation_scope.object_id===id&&
    (session.identity.session_expires??0)>Date.now()/1000)
}
type Journey = {id:string;stakeholder_id?:string;journey_key:string;state:string;intent_type:string;next_action:string}
type Task = {id:string;journey_id:string;title:string;state:string;evidence_required:string[]}
const EVIDENCE_TYPES=["PHOTO","DOCUMENT","NOTE","MEASUREMENT"] as const
type EvidenceType=typeof EVIDENCE_TYPES[number]
type Evidence = {id:string;task_id:string;content_hash:string;storage_status:string;evidence_type:EvidenceType;size_bytes:number}
function validEvidence(e:Evidence,taskId:string){
  return e.task_id===taskId&&validId(e.id,"AREO")&&isDigest(e.content_hash)&&e.storage_status==="DB_STORED"&&
    EVIDENCE_TYPES.includes(e.evidence_type)&&Number.isInteger(e.size_bytes)&&e.size_bytes>0&&e.size_bytes<=1048576
}
type ReviewAssignment = {outcome_id:string;task_id:string;title:string;state:string}
type IncomingHandover = {handover_id:string;task_id:string;state:string;sender_id:string}
type Discovery<T> = {items:T[];next_cursor:string|null}
type Recovery = {task_id:string;state:string;evidence:Evidence[];outcome:Claim|null;handover:HandoverProposal|null;physical_outcome_verified:boolean;payable:boolean}
type Claim = {id:string;task_id:string;state:string;manifest_digest:string}
type ReviewItem = {id:string;type:string;sha256:string;bytes:number}
type Review = {outcome_id:string;task_id:string;state:string;outcome_type:string;notes:string|null;expected_digest:string;manifest_digest:string;manifest:{version:number;task_id:string;items:ReviewItem[];required_types:string[]}|null}
type Receipt = {kind:string;receipt_state:string;outcome_id:string;task_id:string;reviewer_id:string;reviewer_org_id:string;outcome_digest:string;physical_outcome_verified:boolean;payable:boolean;note:string;recorded_at:string}
type HandoverProposal = {id:string;task_id:string;from_party:string;to_party:string;quantity:number|null;unit:string|null;state:string;packet_digest:string}
type HandoverPacket = {state:string;packet_digest:string;packet:{version:number;handover_id:string;task_id:string;journey_id:string;organization_id:string;sender_id:string;recipient_id:string;quantity:number|null;unit:string|null;notes:string|null;evidence:{version:number;task_id:string;organization_id:string;owner_id:string;items:ReviewItem[];required_types:string[]}}}
type HandoverReceipt = {kind:string;receipt_state:string;handover_id:string;task_id:string;recipient_id:string;packet_digest:string;note:string|null;recorded_at:string;current_evidence_verified:boolean;physical_outcome_verified:boolean;payable:boolean}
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
    headers:{...(token?{Authorization:"Bearer "+token}:{}),...(body&&!multipart?{"Content-Type":"application/json"}:{})},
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
async function verifyAndDownload(token:string,path:string,item:ReviewItem,signal:AbortSignal){
  const response=await request(token,path,signal)
  const bytes=await response.arrayBuffer()
  if(bytes.byteLength!==item.bytes||bytes.byteLength>1048576)throw new Error("Evidence length mismatch")
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("")
  if(hash!==item.sha256||signal.aborted)throw new Error("Evidence hash mismatch")
  const url=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}))
  try{const a=document.createElement("a");a.href=url;a.download=item.id+".bin";a.click()}finally{URL.revokeObjectURL(url)}
}
function validHandover(r:HandoverPacket,id:string,identity:Identity){
  const p=r.packet,m=p?.evidence
  return ["PENDING_ACCEPTANCE","ACCEPTED"].includes(r.state)&&isDigest(r.packet_digest)&&
    p?.version===1&&p.handover_id===id&&validId(p.task_id,"ART")&&validId(p.journey_id,"ARJ")&&
    p.organization_id===identity.organization_id&&p.recipient_id===identity.user_id&&
    typeof p.sender_id==="string"&&p.sender_id!==identity.user_id&&p.sender_id.length>0&&
    (p.quantity===null||typeof p.quantity==="number"&&Number.isFinite(p.quantity)&&p.quantity>0)&&
    (p.unit===null||typeof p.unit==="string")&&(p.notes===null||typeof p.notes==="string")&&
    m?.version===2&&m.task_id===p.task_id&&m.organization_id===p.organization_id&&m.owner_id===p.sender_id&&
    Array.isArray(m.items)&&m.items.length>=1&&m.items.length<=8&&new Set(m.items.map(i=>i.id)).size===m.items.length&&
    m.items.every(i=>validId(i.id,"AREO")&&["PHOTO","DOCUMENT","NOTE","MEASUREMENT"].includes(i.type)&&
      isDigest(i.sha256)&&Number.isInteger(i.bytes)&&i.bytes>0&&i.bytes<=1048576)&&
    Array.isArray(m.required_types)&&m.required_types.every(t=>m.items.some(i=>i.type===t))
}
function HandoverWorkspace({session,disconnect}:{session:Session;disconnect:()=>void}){
  const [id,setId]=useState("")
  const [incoming,setIncoming]=useState<Discovery<IncomingHandover>|null>(null)
  const [packet,setPacket]=useState<HandoverPacket|null>(null)
  const [verified,setVerified]=useState<string[]>([])
  const [note,setNote]=useState("")
  const [confirmed,setConfirmed]=useState(false)
  const [receipt,setReceipt]=useState<HandoverReceipt|null>(null)
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function clear(){setPacket(null);setVerified([]);setNote("");setConfirmed(false);setReceipt(null)}
  async function perform(fn:(signal:AbortSignal)=>Promise<void>,mutation=false){
    if(pending.current||(mutation&&!mayMutate(session,"handover",id)))return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("")
    try{await fn(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof RequestError&&(error.status===401||error.status===403)){disconnect();return}
      clear()
      setMessage(error instanceof RequestError&&error.status<500?error.message:
        mutation?"Acknowledgement not confirmed. Recover the historical receipt before another submission.":"Handover unavailable. Reload the exact packet.")
    }finally{if(!controller.signal.aborted){pending.current=null;setBusy(false)}}
  }
  async function discover(signal:AbortSignal,after?:string){
    setIncoming(null);clear();setId("")
    const p=await call<Discovery<IncomingHandover>>(session.token,"/api/v1/transactions/handovers?limit=25"+(after?"&after="+idPath(after):""),signal)
    if(!Array.isArray(p.items)||p.items.length>25||p.items.some(r=>!validId(r.handover_id,"ARH")||!validId(r.task_id,"ART")||
      !["PENDING_ACCEPTANCE","ACCEPTED"].includes(r.state)||typeof r.sender_id!=="string"||r.sender_id===session.identity.user_id)||
      (p.next_cursor!==null&&!validId(p.next_cursor,"ARH")))throw new Error("Unexpected handover page")
    setIncoming(p)
  }
  const base="/api/v1/transactions/handovers/"+idPath(id)
  async function recover(signal:AbortSignal,expected?:string){
    const r=await call<HandoverReceipt>(session.token,base+"/receipt",signal)
    if(r.kind!=="handover_acknowledgement"||r.receipt_state!=="RECORDED"||r.handover_id!==id||
      r.recipient_id!==session.identity.user_id||!validId(r.task_id,"ART")||!isDigest(r.packet_digest)||
      (expected!==undefined&&expected!==r.packet_digest)||r.current_evidence_verified!==false||
      r.physical_outcome_verified!==false||r.payable!==false)throw new Error("Unexpected receipt")
    setReceipt(r)
  }
  return <div className="walk-panel" aria-label="Handover recipient workspace">
    <div className="walk-label">EVIDENCE-BOUND HANDOVER RECIPIENT</div>
    <p>{session.identity.user_id} · {session.identity.organization_id} · {session.identity.role}</p>
    <button className="economy-action" onClick={disconnect}>Disconnect and clear workspace</button>
    <p>Only the exact authorized recipient may inspect and acknowledge a proposal. No payment, physical certification or cross-organization transfer is authorized here.</p>
    <button className="economy-action" disabled={busy} onClick={()=>void perform(signal=>discover(signal))}>Find my incoming handovers</button>
    {incoming&&<div className="journey-card" aria-label="Incoming handovers">
      {incoming.items.length===0?<span>No incoming handovers on this page.</span>:incoming.items.map(r=><button key={r.handover_id} disabled={busy} onClick={()=>{clear();setId(r.handover_id)}}>{r.state} · {r.sender_id} · {r.handover_id}</button>)}
      {incoming.next_cursor&&<button disabled={busy} onClick={()=>void perform(signal=>discover(signal,incoming.next_cursor!))}>Next handovers</button>}
      <span>Select a record, then inspect its current packet or recover its historical receipt.</span>
    </div>}
    <div className="ask-row"><input aria-label="Handover identifier" value={id} disabled={busy} onChange={e=>{clear();setId(e.target.value.trim())}}/>
      <button disabled={busy||!validId(id,"ARH")} onClick={()=>void perform(async signal=>{
        clear();const r=await call<HandoverPacket>(session.token,base+"/packet",signal)
        if(!validHandover(r,id,session.identity))throw new Error("Invalid packet")
        setPacket(r)
      })}>Inspect handover packet</button></div>
    <button className="economy-action" disabled={busy||!validId(id,"ARH")} onClick={()=>void perform(async signal=>{clear();await recover(signal)})}>Recover handover receipt</button>
    {packet&&<div className="journey-card">
      <b>{packet.state} · {packet.packet.handover_id}</b><span>Task: {packet.packet.task_id}</span>
      <span>Sender: {packet.packet.sender_id}</span><span>Recipient: {packet.packet.recipient_id}</span>
      <span>Quantity: {packet.packet.quantity??"Not specified"} {packet.packet.unit??""}</span>
      <span>Proposal notes: {packet.packet.notes??"None"}</span><span>Exact packet digest: {packet.packet_digest}</span>
      {packet.packet.evidence.items.map(item=><div key={item.id}>
        <span>{item.type} · {item.id} · {item.bytes} bytes · SHA-256 {item.sha256}</span>
        <button className="economy-action" disabled={busy} onClick={()=>void perform(async signal=>{
          await verifyAndDownload(session.token,base+"/packet/evidence/"+idPath(item.id),item,signal)
          setVerified(previous=>Array.from(new Set([...previous,item.id])))
        })}>{verified.includes(item.id)?"Download handover evidence again":"Verify and download handover evidence"}</button>
      </div>)}
      {packet.state==="PENDING_ACCEPTANCE"&&<>
        <label>Handover acknowledgement note<textarea aria-label="Handover acknowledgement note" maxLength={1000} value={note} disabled={busy} onChange={e=>{setNote(e.target.value);setConfirmed(false)}}/></label>
        <label><input type="checkbox" checked={confirmed} disabled={busy||!mayMutate(session,"handover",id)||verified.length!==packet.packet.evidence.items.length} onChange={e=>setConfirmed(e.target.checked)}/> I examined the exact terms and all evidence objects. I acknowledge the handover only.</label>
        <button className="economy-action" disabled={busy||!mayMutate(session,"handover",id)||!confirmed||!note.trim()||verified.length!==packet.packet.evidence.items.length} onClick={()=>void perform(async signal=>{
          const r=await call<{id:string;state:string;accepted_by:string;accepted_at:string}>(session.token,base+"/accept",signal,{expected_digest:packet.packet_digest,notes:note.trim()})
          if(r.id!==id||r.state!=="ACCEPTED"||r.accepted_by!==session.identity.user_id||!r.accepted_at)throw new Error("Unexpected acknowledgement")
          const digest=packet.packet_digest;clear();await recover(signal,digest)
        },true)}>Acknowledge exact handover</button>
      </>}
    </div>}
    {receipt&&<div className="journey-card"><b>Handover receipt recorded</b><span>{receipt.handover_id} · {receipt.recorded_at}</span><span>{receipt.note}</span><span>Digest: {receipt.packet_digest}</span><strong>Historical acknowledgement only · Not payable</strong></div>}
    <p role="status">{busy?"Request in progress":message}</p>
  </div>
}

function DocumentaryWorkspace({session,disconnect}:{session:Session;disconnect:()=>void}){
  const [task,setTask]=useState("")
  const [assignments,setAssignments]=useState<Discovery<ReviewAssignment>|null>(null)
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
    if(pending.current||(mutation&&!mayMutate(session,"review",outcome)))return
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
  async function discover(signal:AbortSignal,after?:string){
    setAssignments(null);clear();setTask("");setOutcome("")
    const p=await call<Discovery<ReviewAssignment>>(session.token,"/api/v1/work/review-assignments?limit=25"+(after?"&after="+idPath(after):""),signal)
    if(!Array.isArray(p.items)||p.items.length>25||p.items.some(r=>!validId(r.outcome_id,"ARO")||!validId(r.task_id,"ART")||
      !["CLAIMED","DOCUMENTED"].includes(r.state)||typeof r.title!=="string")||
      (p.next_cursor!==null&&!validId(p.next_cursor,"ARO")))throw new Error("Unexpected assignment page")
    setAssignments(p)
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
    <button className="economy-action" disabled={busy} onClick={()=>void perform(signal=>discover(signal))}>Find my review assignments</button>
    {assignments&&<div className="journey-card" aria-label="Review assignments">
      {assignments.items.length===0?<span>No review assignments on this page.</span>:assignments.items.map(r=><button key={r.outcome_id} disabled={busy} onClick={()=>{clear();setTask(r.task_id);setOutcome(r.outcome_id)}}>{r.title} · {r.state} · {r.outcome_id}</button>)}
      {assignments.next_cursor&&<button disabled={busy} onClick={()=>void perform(signal=>discover(signal,assignments.next_cursor!))}>Next assignments</button>}
      <span>Select a record, then inspect its current claim or recover its historical receipt.</span>
    </div>}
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
          await verifyAndDownload(session.token,"/api/v1/work/tasks/"+idPath(task)+"/evidence/"+idPath(item.id),item,signal)
          setVerified(previous=>Array.from(new Set([...previous,item.id])))
        })}>{verified.includes(item.id)?"Download again":"Verify bytes and download"}</button>
      </div>)}
      {packet.state==="CLAIMED"&&<>
        <label>Documentary review note<textarea aria-label="Documentary review note" maxLength={1000} value={note} disabled={busy} onChange={e=>{setNote(e.target.value);setConfirmed(false)}}/></label>
        <label><input type="checkbox" checked={confirmed} disabled={busy||!mayMutate(session,"review",outcome)||verified.length!==packet.manifest!.items.length} onChange={e=>setConfirmed(e.target.checked)}/> I examined every submitted evidence object and understand this is documentary review only.</label>
        <button className="economy-action" disabled={busy||!mayMutate(session,"review",outcome)||!confirmed||!note.trim()||verified.length!==packet.manifest!.items.length} onClick={()=>void perform(async signal=>{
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
  const [journeyList,setJourneyList]=useState<Discovery<Journey>|null>(null)
  const [taskList,setTaskList]=useState<Discovery<Task>|null>(null)
  const [recovered,setRecovered]=useState<Recovery|null>(null)
  const [required,setRequired]=useState<EvidenceType[]>(["PHOTO"])
  const [evidenceItems,setEvidenceItems]=useState<Evidence[]>([])
  const [selectedIds,setSelectedIds]=useState<string[]>([])
  const [evidenceType,setEvidenceType]=useState<EvidenceType>("PHOTO")
  const [observation,setObservation]=useState("")
  const [fileEpoch,setFileEpoch]=useState(0)
  const [file,setFile]=useState<File|null>(null)
  const [writeHold,setWriteHold]=useState(false)
  const heldTask=useRef<string|null>(null)
  function resetCapture(){
    setFile(null);setObservation("");setFileEpoch(n=>n+1)
  }
  function resetEvidence(){
    setEvidenceItems([]);setSelectedIds([]);setEvidenceType("PHOTO");resetCapture()
  }
  function toggleEvidence(id:string,checked:boolean){
    setSelectedIds(previous=>checked?Array.from(new Set([...previous,id])):previous.filter(x=>x!==id))
  }
  const [claim,setClaim]=useState<Claim|null>(null)
  const [claimNote,setClaimNote]=useState("")
  const [recipient,setRecipient]=useState("")
  const [quantity,setQuantity]=useState("")
  const [unit,setUnit]=useState("")
  const [handoverNote,setHandoverNote]=useState("")
  const [proposal,setProposal]=useState<HandoverProposal|null>(null)
  function clearProposal(){setRecipient("");setQuantity("");setUnit("");setHandoverNote("");setProposal(null)}
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const [listening,setListening]=useState(false)
  const active=useRef<AbortController|null>(null)
  const voice=useRef<any>(null)
  useEffect(()=>()=>{active.current?.abort();voice.current?.abort()},[])
  async function perform(action:(signal:AbortSignal)=>Promise<void>,mutation=false,transitionId?:string){
    if(active.current||(mutation&&(writeHold||(session.readOnly&&(!transitionId||!mayMutate(session,"transition",transitionId))))))return
    const controller=new AbortController()
    active.current=controller;setBusy(true);setMessage("")
    try{await action(controller.signal)}
    catch(error){
      if(controller.signal.aborted)return
      if(error instanceof RequestError&&(error.status===401||error.status===403)){disconnect();return}
      if(mutation&&(!(error instanceof RequestError)||error.status>=500)){
        heldTask.current=task?.id??null
        setWriteHold(true)
      }
      setMessage(error instanceof RequestError&&error.status<500?error.message:
        mutation?"Request not confirmed. Do not resubmit automatically; recover using the recorded identifier or contact the operator.":"Request unavailable. Nothing has been queued for synchronization.")
    }finally{if(!controller.signal.aborted){active.current=null;setBusy(false)}}
  }
  function setJourneyRecord(j:Journey){
    if(!validId(j.id,"ARJ")||j.stakeholder_id!==undefined&&j.stakeholder_id!==session.identity.user_id)throw new Error("Unexpected journey")
    setJourney(j);setJourneyId(j.id);setTaskList(null);setRecovered(null);setTask(null);setTaskId("");resetEvidence();setClaim(null);setClaimNote("");clearProposal()
  }
  function setTaskRecord(t:Task){
    if(!journey||!validId(t.id,"ART")||t.journey_id!==journey.id)throw new Error("Unexpected task")
    setTask(t);setTaskId(t.id);setRecovered(null);resetEvidence();setClaim(null);setClaimNote("");clearProposal()
  }
  async function discoverJourneys(signal:AbortSignal,after?:string){
    setJourneyList(null)
    const p=await call<Discovery<Journey>>(session.token,"/api/v1/journeys?limit=25"+(after?"&after="+idPath(after):""),signal)
    if(!Array.isArray(p.items)||p.items.length>25||p.items.some(j=>!validId(j.id,"ARJ")||j.stakeholder_id!==session.identity.user_id)||
      (p.next_cursor!==null&&!validId(p.next_cursor,"ARJ")))throw new Error("Unexpected discovery page")
    setJourneyList(p)
  }
  async function discoverTasks(signal:AbortSignal,after?:string){
    if(!journey)return
    setTaskList(null)
    const p=await call<Discovery<Task>>(session.token,"/api/v1/work/tasks?journey_id="+idPath(journey.id)+"&limit=25"+(after?"&after="+idPath(after):""),signal)
    if(!Array.isArray(p.items)||p.items.length>25||p.items.some(t=>!validId(t.id,"ART")||t.journey_id!==journey.id)||
      (p.next_cursor!==null&&!validId(p.next_cursor,"ART")))throw new Error("Unexpected task page")
    setTaskList(p)
  }
  async function recoverTask(signal:AbortSignal){
    if(!task)return
    setRecovered(null);resetEvidence();setClaim(null);clearProposal()
    const r=await call<Recovery>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/recovery",signal)
    if(r.task_id!==task.id||r.physical_outcome_verified!==false||r.payable!==false||!Array.isArray(r.evidence)||r.evidence.length>8||
      r.evidence.some(e=>!validEvidence(e,task.id))||new Set(r.evidence.map(e=>e.id)).size!==r.evidence.length||
      (r.outcome&&(!validId(r.outcome.id,"ARO")||r.outcome.task_id!==task.id||!isDigest(r.outcome.manifest_digest)))||
      (r.handover&&(!validId(r.handover.id,"ARH")||r.handover.task_id!==task.id||r.handover.from_party!==session.identity.user_id||!isDigest(r.handover.packet_digest))))
      throw new Error("Unexpected recovery records")
    setTask({...task,state:r.state});setRecovered(r);setEvidenceItems(r.evidence);setClaim(r.outcome);setProposal(r.handover)
    if(heldTask.current===task.id){heldTask.current=null;setWriteHold(false)}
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
  const chosen=evidenceItems.filter(e=>selectedIds.includes(e.id))
  const missing=(task?.evidence_required??[]).filter(kind=>!chosen.some(e=>e.evidence_type===kind))
  const ready=chosen.length>0&&chosen.length<=8&&missing.length===0
  const captureBytes=evidenceType==="NOTE"?new TextEncoder().encode(observation.trim()).length:file?.size??0
  async function uploadEvidence(signal:AbortSignal){
    if(!task||captureBytes<1||captureBytes>1048576||evidenceItems.length>=8)return
    const payload=evidenceType==="NOTE"?new File([observation.trim()],"observation.txt",{type:"text/plain"}):file
    if(!payload)return
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await payload.arrayBuffer())),b=>b.toString(16).padStart(2,"0")).join("")
    const form=new FormData();form.append("file",payload)
    const e=await call<Evidence>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/evidence?evidence_type="+evidenceType,signal,form)
    if(!validEvidence(e,task.id)||e.evidence_type!==evidenceType||e.size_bytes!==payload.size||e.content_hash!==digest||
      evidenceItems.some(previous=>previous.id===e.id))throw new Error("Unexpected evidence response")
    setEvidenceItems(previous=>[...previous,e]);toggleEvidence(e.id,true);resetCapture()
  }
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
        <button disabled={busy||session.readOnly||!input.trim()} onClick={()=>void perform(async signal=>{
          const data=await call<Advisory>(session.token,"/api/v1/ai/understand",signal,{message:input,context})
          if(data.advisory_only!==true)throw new Error("Unexpected advisory")
          setReply(data)
        })}>Ask ARANYA</button></div>
      <p>Voice recognition may use your browser provider. AI advice does not create work automatically.</p>
      {reply&&<div className="journey-card"><b>Advisory only</b><span>{reply.ai?.reply||reply.journey?.next_action||"Review your intent."}</span></div>}
      <button className="economy-action" disabled={busy||session.readOnly||writeHold||!input.trim()||!!journey} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys",signal,{message:input,context})),true)}>Create journey</button>
      <button className="economy-action" disabled={busy} onClick={()=>void perform(signal=>discoverJourneys(signal))}>Find my journeys</button>
      {journeyList&&<div className="journey-card" aria-label="My journeys">
        {journeyList.items.length===0?<span>No journeys on this page.</span>:journeyList.items.map(j=><button key={j.id} disabled={busy} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys/"+idPath(j.id),signal)))}>{j.journey_key} · {j.state} · {j.id}</button>)}
        {journeyList.next_cursor&&<button disabled={busy} onClick={()=>void perform(signal=>discoverJourneys(signal,journeyList.next_cursor!))}>Next journeys</button>}
      </div>}
      <div className="ask-row"><input aria-label="Existing journey identifier" value={journeyId} disabled={busy} onChange={e=>setJourneyId(e.target.value.trim())}/><button disabled={busy||!validId(journeyId,"ARJ")} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys/"+idPath(journeyId),signal)))}>Open journey</button></div>
      {journey&&<div className="journey-card"><b>{journey.id}</b><span>{journey.journey_key} · {journey.state}</span><span>{journey.next_action}</span>
        {journey.state==="INTENT_IDENTIFIED"&&<button className="economy-action" disabled={busy||session.readOnly||writeHold||journey.intent_type==="UNKNOWN"} onClick={()=>void perform(async signal=>setJourneyRecord(await call<Journey>(session.token,"/api/v1/journeys/"+idPath(journey.id)+"/advance",signal,{state:"INTENT_CONFIRMED",next_action:"plan_work"})),true)}>Confirm intent</button>}</div>}
    </div>
    {journey?.state==="INTENT_CONFIRMED"&&<div className="walk-panel" aria-label="Task workspace">
      <div className="walk-label">2 · PLAN AND EXECUTE WORK</div>
      {!task&&<div aria-label="Required evidence types">
        <p>Select evidence required for this new task.</p>
        {EVIDENCE_TYPES.map(kind=><label key={kind}><input type="checkbox" checked={required.includes(kind)} disabled={busy||session.readOnly||writeHold}
          onChange={e=>setRequired(previous=>e.target.checked?[...previous,kind]:previous.filter(x=>x!==kind))}/> {kind}</label>)}
      </div>}
      <div className="ask-row"><input aria-label="Task title" maxLength={200} value={title} disabled={busy} onChange={e=>setTitle(e.target.value)}/><button disabled={busy||session.readOnly||writeHold||title.trim().length<2||!!task||required.length===0} onClick={()=>void perform(async signal=>setTaskRecord(await call<Task>(session.token,"/api/v1/work/tasks",signal,{journey_id:journey.id,task_type:"SERVICE",title:title.trim(),evidence_required:required})),true)}>{required.length===1&&required[0]==="PHOTO"?"Create photo-evidence task":"Create evidence task"}</button></div>
      <button className="economy-action" disabled={busy} onClick={()=>void perform(signal=>discoverTasks(signal))}>Find journey tasks</button>
      {taskList&&<div className="journey-card" aria-label="Journey tasks">
        {taskList.items.length===0?<span>No tasks on this page.</span>:taskList.items.map(t=><button key={t.id} disabled={busy} onClick={()=>void perform(async signal=>setTaskRecord(await call<Task>(session.token,"/api/v1/work/tasks/"+idPath(t.id),signal)))}>{t.title} · {t.state} · {t.id}</button>)}
        {taskList.next_cursor&&<button disabled={busy} onClick={()=>void perform(signal=>discoverTasks(signal,taskList.next_cursor!))}>Next tasks</button>}
      </div>}
      <div className="ask-row"><input aria-label="Existing task identifier" value={taskId} disabled={busy} onChange={e=>setTaskId(e.target.value.trim())}/><button disabled={busy||!validId(taskId,"ART")} onClick={()=>void perform(async signal=>setTaskRecord(await call<Task>(session.token,"/api/v1/work/tasks/"+idPath(taskId),signal)))}>Open task</button></div>
      {task&&<div className="journey-card"><b>{task.id} · {task.title}</b><span>{task.state}</span>
        <button className="economy-action" disabled={busy} onClick={()=>void perform(recoverTask)}>Recover saved task records</button>
        {recovered&&<div aria-label="Recovered task records">
          <b>Committed task records</b>
          {recovered.evidence.map(e=><div key={e.id}><span>{e.evidence_type} · {e.id} · {e.size_bytes} bytes</span>
            {e.evidence_type==="PHOTO"&&["IN_PROGRESS","EVIDENCE_PENDING"].includes(task.state)&&!recovered.handover&&<button disabled={busy||session.readOnly||writeHold} onClick={()=>toggleEvidence(e.id,true)}>Select saved photo</button>}</div>)}
          {recovered.outcome&&<span>Outcome: {recovered.outcome.id} · {recovered.outcome.state}</span>}
          {recovered.handover&&<span>Handover: {recovered.handover.id} · {recovered.handover.state}</span>}
          <span>Recovered records are not physical verification or payment authorization.</span>
        </div>}
        {nextState&&<button className="economy-action" disabled={busy||!mayMutate(session,"transition",task.id)||writeHold} onClick={()=>void perform(async signal=>{const t=await call<Task>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/state",signal,{state:nextState});if(t.id!==task.id||t.state!==nextState)throw new Error("Unexpected task state");setTaskRecord(t)},true,task.id)}>{nextState==="ACCEPTED"?"Accept work":"Start work"}</button>}
        {["IN_PROGRESS","EVIDENCE_PENDING"].includes(task.state)&&<>
        <div aria-label="Task evidence collection">
          <p>Required: {task.evidence_required.join(", ")||"None specified"}. Up to 8 objects, 1 MiB each. Labels describe submitted material, not certification.</p>
          <label>Evidence type<select aria-label="Evidence type" value={evidenceType} disabled={busy||session.readOnly||writeHold} onChange={e=>{setEvidenceType(e.target.value as EvidenceType);resetCapture()}}>
            {EVIDENCE_TYPES.map(kind=><option key={kind} value={kind}>{kind}</option>)}
          </select></label>
          {evidenceType==="NOTE"?<label>Field observation<textarea aria-label="Field observation" value={observation} maxLength={10000} disabled={busy||session.readOnly||writeHold} onChange={e=>setObservation(e.target.value)}/></label>:
          <label>{evidenceType==="PHOTO"?"Task photo (maximum 1 MiB)":evidenceType==="DOCUMENT"?"Task document (maximum 1 MiB)":"Instrument record (maximum 1 MiB)"}
            <input key={fileEpoch} aria-label={evidenceType==="PHOTO"?"Task photo":evidenceType==="DOCUMENT"?"Task document":"Instrument record"} type="file"
              accept={evidenceType==="PHOTO"?"image/*":evidenceType==="DOCUMENT"?".pdf,.txt,.csv,.json,.docx":".json,.csv,.txt"} capture={evidenceType==="PHOTO"?"environment":undefined}
              disabled={busy||session.readOnly||writeHold} onChange={e=>setFile(e.target.files?.[0]||null)}/></label>}
          <button className="economy-action" disabled={busy||session.readOnly||writeHold||captureBytes<1||captureBytes>1048576||evidenceItems.length>=8} onClick={()=>void perform(uploadEvidence,true)}>Upload to this task</button>
          {evidenceItems.map(e=><div key={e.id}>
            <span>Stored evidence: {e.id} · SHA-256 {e.content_hash}. Physical verification pending.</span>
            <label><input type="checkbox" aria-label={"Include "+e.id} checked={selectedIds.includes(e.id)} disabled={busy||session.readOnly||writeHold} onChange={event=>toggleEvidence(e.id,event.target.checked)}/>
              Include {e.evidence_type} · {e.size_bytes} bytes</label>
          </div>)}
          <p role="status">Selected {chosen.length} of {evidenceItems.length} objects. {missing.length?"Missing required types: "+missing.join(", "):"Required evidence types covered."}</p>
          <p>Measurement uploads are documentary records only; instrument authority and physical verification are not established.</p>
        </div>
        {ready&&!claim&&<>
          <label>Outcome claim note<textarea aria-label="Outcome claim note" maxLength={1000} disabled={busy} value={claimNote} onChange={e=>setClaimNote(e.target.value)}/></label>
          <button className="economy-action" disabled={busy||session.readOnly||writeHold||!ready||!claimNote.trim()} onClick={()=>void perform(async signal=>{
            const c=await call<Claim>(session.token,"/api/v1/work/tasks/"+idPath(task.id)+"/outcomes",signal,
              {outcome_type:"SERVICE",notes:claimNote.trim(),evidence_ids:chosen.map(e=>e.id).sort()})
            if(!validId(c.id,"ARO")||c.task_id!==task.id||c.state!=="CLAIMED"||!isDigest(c.manifest_digest))throw new Error("Unexpected claim")
            setClaim(c);setTask({...task,state:"EVIDENCE_PENDING"})
          },true)}>Submit outcome claim</button>
        </>}
        {claim&&<div className="journey-card"><b>Outcome claimed: {claim.id}</b><span>Manifest digest: {claim.manifest_digest}</span><span>Provide the task and outcome identifiers through an authorized independent review assignment. No payment or physical verification.</span></div>}
        {ready&&!proposal&&<div className="journey-card">
          <b>Propose evidence-bound handover</b>
          <p>Only an eligible active counterparty within your organization can receive the proposal.</p>
          <label>Recipient identifier<input aria-label="Handover recipient identifier" maxLength={100} value={recipient} disabled={busy} onChange={e=>setRecipient(e.target.value)}/></label>
          <label>Quantity (optional)<input aria-label="Handover quantity" type="number" min="0" step="any" value={quantity} disabled={busy} onChange={e=>setQuantity(e.target.value)}/></label>
          <label>Unit (optional)<input aria-label="Handover unit" maxLength={40} value={unit} disabled={busy} onChange={e=>setUnit(e.target.value)}/></label>
          <label>Proposal note<textarea aria-label="Handover proposal note" maxLength={1000} value={handoverNote} disabled={busy} onChange={e=>setHandoverNote(e.target.value)}/></label>
          <button className="economy-action" disabled={busy||session.readOnly||writeHold||!ready||!recipient.trim()||recipient.trim()===session.identity.user_id||!handoverNote.trim()||
            (quantity!==""&&(!Number.isFinite(Number(quantity))||Number(quantity)<=0||!unit.trim()))||
            (quantity===""&&!!unit.trim())} onClick={()=>void perform(async signal=>{
              const to=recipient.trim(),qty=quantity===""?null:Number(quantity),u=unit.trim()||null
              const h=await call<HandoverProposal>(session.token,"/api/v1/transactions/tasks/"+idPath(task.id)+"/handover",signal,
                {to_party:to,quantity:qty,unit:u,notes:handoverNote.trim(),evidence_ids:chosen.map(e=>e.id).sort()})
              if(!validId(h.id,"ARH")||h.task_id!==task.id||h.from_party!==session.identity.user_id||h.to_party!==to||
                h.quantity!==qty||h.unit!==u||h.state!=="PENDING_ACCEPTANCE"||!isDigest(h.packet_digest))throw new Error("Unexpected proposal")
              setProposal(h);setTask({...task,state:"HANDOVER_PENDING"});setFile(null)
            },true)}>Submit handover proposal</button>
        </div>}
        </>}
        {proposal&&<div className="journey-card"><b>Handover proposed: {proposal.id}</b><span>Recipient: {proposal.to_party}</span><span>Packet digest: {proposal.packet_digest}</span><span>{proposal.state==="ACCEPTED"?"Acknowledgement recorded; no settlement.":"Share the identifier with the authorized recipient. Acknowledgement is pending; no settlement."}</span></div>}
      </div>}
    </div>}
    <div className="walk-panel" role="status" aria-live="polite">{busy?"Request in progress":message||"No automatic retry, offline upload or settlement."}{writeHold&&<p>Unconfirmed write. Only recovery of the affected task can clear its workspace hold. For an unconfirmed journey or task creation, reconcile with the operator before reconnecting.</p>}</div>
  </>
}

export default function EconomyHome(){
  const [token,setToken]=useState("")
  const [providerMode,setProviderMode]=useState(false)
  const [challenge,setChallenge]=useState<{nonce:string;expires_at:number}|null>(null)
  const [assertion,setAssertion]=useState("")
  const [session,setSession]=useState<Session|null>(null)
  const [mode,setMode]=useState<"work"|"handover">("work")
  const [message,setMessage]=useState("")
  const [busy,setBusy]=useState(false)
  const pending=useRef<AbortController|null>(null)
  useEffect(()=>()=>pending.current?.abort(),[])
  function disconnect(){pending.current?.abort();pending.current=null;setSession(null);setMode("work");setToken("");setProviderMode(false);setChallenge(null);setAssertion("");setBusy(false);setMessage("Disconnected. Workspace data cleared.")}
  useEffect(()=>{
    if(!session?.readOnly)return
    const remaining=session.identity.session_expires!*1000-Date.now()
    const timeout=window.setTimeout(()=>disconnect(),Math.max(0,remaining))
    return ()=>window.clearTimeout(timeout)
  },[session])
  async function connect(key=token.trim(),provider=false){
    if(pending.current||!key)return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("")
    try{
      const identity=await call<Identity>(key,"/api/v1/ai/session",controller.signal)
      if(!identity.user_id||!identity.organization_id||!identity.role||identity.role.startsWith("FOREST_"))throw new Error("Invalid identity")
      const readOnly=identity.access_profile==="EPOCH_READ_ONLY"||identity.access_profile==="EPOCH_SCOPED_WRITE"
      if(identity.access_profile!==undefined||identity.mutation_enabled!==undefined||identity.session_expires!==undefined||identity.mutation_scope!==undefined){
        if(!readOnly||!Number.isInteger(identity.session_expires)||identity.session_expires!<=Date.now()/1000||identity.session_expires!>Date.now()/1000+300)throw new Error("Invalid session capability")
        const scope=identity.mutation_scope
        if(identity.access_profile==="EPOCH_READ_ONLY"){
          if(identity.mutation_enabled!==false||scope!==undefined)throw new Error("Invalid read-only capability")
        }else{
          const prefix=scope?.operation==="transition"?"ART":scope?.operation==="review"?"ARO":scope?.operation==="handover"?"ARH":null
          if(identity.mutation_enabled!==true||!prefix||!scope||!validId(scope.object_id,prefix))throw new Error("Invalid mutation scope")
        }
      }
      if(provider&&(!readOnly||identity.access_profile!=="EPOCH_READ_ONLY"||identity.mutation_enabled!==false))throw new Error("Unqualified provider session")
      if(controller.signal.aborted)return
      setSession({token:key,identity,readOnly});setToken("");setAssertion("");setChallenge(null);setProviderMode(false)
    }catch{if(!controller.signal.aborted){setToken("");setMessage("Connection denied or unavailable. Use an existing authorized commercial access token.")}}
    finally{if(!controller.signal.aborted){pending.current=null;setBusy(false)}}
  }
  useEffect(()=>{
    if(!challenge)return
    const timer=window.setTimeout(()=>{setChallenge(null);setAssertion("");setMessage("Authentication challenge expired. Request a new challenge.")},Math.max(0,challenge.expires_at*1000-Date.now()))
    return ()=>window.clearTimeout(timer)
  },[challenge])
  async function beginProvider(){
    if(pending.current||process.env.NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB!=="true")return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("");setAssertion("");setChallenge(null)
    try{
      const c=await call<{nonce:string;expires_at:number;production_authorized:boolean}>("","/api/v1/identity/credential/challenge",controller.signal,{})
      if(!isDigest(c.nonce)||!Number.isInteger(c.expires_at)||c.expires_at<=Date.now()/1000||c.expires_at>Date.now()/1000+120||c.production_authorized!==false)throw new Error("Invalid challenge")
      if(!controller.signal.aborted){setProviderMode(true);setChallenge(c)}
    }catch{if(!controller.signal.aborted)setMessage("Identity provider qualification service unavailable.")}
    finally{if(!controller.signal.aborted){pending.current=null;setBusy(false)}}
  }
  async function exchangeProvider(){
    if(pending.current||!challenge||challenge.expires_at<=Date.now()/1000||!assertion.trim())return
    const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("")
    let issued:string|undefined
    try{
      const result=await call<{access_token:string;expires_at:number;production_authorized:boolean}>("","/api/v1/identity/credential/exchange",controller.signal,{assertion:assertion.trim()})
      if(typeof result.access_token!=="string"||!result.access_token||result.access_token.length>8192||!Number.isInteger(result.expires_at)||result.expires_at<=Date.now()/1000||result.expires_at>Date.now()/1000+300||result.production_authorized!==false)throw new Error("Invalid exchanged credential")
      if(!controller.signal.aborted)issued=result.access_token
    }catch{if(!controller.signal.aborted)setMessage("Credential exchange denied or unconfirmed. Request a new challenge; do not reuse the assertion.")}
    finally{if(!controller.signal.aborted){pending.current=null;setBusy(false);setAssertion("");setChallenge(null)}}
    if(issued&&!controller.signal.aborted)await connect(issued,true)
  }
  return <main className="aranya-shell" data-economy-session={session?"connected":"disconnected"}><section className="aranya-world">
    <div className="topline"><span>ARANYA</span><span className="status">Pilot workspace · production HOLD</span></div>
    <div className="welcome"><p className="kicker">ARANYA / NATURE-BASED ECONOMY</p><a className="domain-back" href="/">All ARANYA workspaces</a><p><a className="domain-back" href="/economy/administration">Stakeholder administration (qualification)</a></p><h1>Jungle se baat karo.</h1><p>Apni baat apne tareeke se batao. Real work, evidence and authorized decisions.</p></div>
    {session?<>{session.readOnly&&<section className="walk-panel" aria-label="Session capability">
      <div className="walk-label">{session.identity.mutation_scope?"SCOPED EPOCH QUALIFICATION SESSION":"READ-ONLY EPOCH SESSION"}</div>
      {session.identity.mutation_scope?<p>Only {session.identity.mutation_scope.operation} on {session.identity.mutation_scope.object_id} is enabled in this laboratory session. All other mutations remain disabled.</p>:<p>Authorized records and historical receipts can be inspected. Creation, AI submission, evidence uploads, reviews and acknowledgements are disabled.</p>}
      <p>Session expires at {new Date(session.identity.session_expires!*1000).toLocaleTimeString()}. Revocation clears the workspace on the next denied request.</p>
    </section>}{session.identity.role==="COMPLIANCE"?<DocumentaryWorkspace session={session} disconnect={disconnect}/>:<>
      <div className="walk-panel" aria-label="Commercial workspace selection">
        <div className="walk-actions"><button aria-pressed={mode==="work"} onClick={()=>setMode("work")}>Work and proposals</button><button aria-pressed={mode==="handover"} onClick={()=>setMode("handover")}>Receive handover</button></div>
        <p>Changing workspace clears unsaved inputs. Recorded identifiers remain in the authoritative database.</p>
      </div>
      {mode==="work"?<EconomyWorkspace session={session} disconnect={disconnect}/>:<HandoverWorkspace session={session} disconnect={disconnect}/>}
    </>}</>:<form className="walk-panel" onSubmit={e=>{e.preventDefault();void connect()}}>
      <div className="walk-label">AUTHORIZED ACCESS</div><p>Use a token provided by an authorized operator. Tokens remain in page memory only.</p>
      <div className="ask-row"><input aria-label="Commercial access token" type="password" autoComplete="off" maxLength={8192} value={token} disabled={busy} onChange={e=>setToken(e.target.value)}/><button disabled={busy||!token.trim()}>Connect</button></div>
      {process.env.NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB==="true"&&<section className="journey-card" aria-label="Identity provider qualification">
        <h2>Identity provider sign-in (laboratory)</h2><p>Independent provider assertion required. This is not production authentication.</p>
        <button type="button" disabled={busy} onClick={()=>void beginProvider()}>Request authentication challenge</button>
        {providerMode&&challenge&&<><span>Challenge: {challenge.nonce}</span><p>Provide this challenge to the authorized synthetic verifier, then enter its signed assertion.</p>
          <label>Signed provider assertion<textarea aria-label="Signed provider assertion" autoComplete="off" maxLength={8192} disabled={busy} value={assertion} onChange={e=>setAssertion(e.target.value)}/></label>
          <button type="button" disabled={busy||!assertion.trim()} onClick={()=>void exchangeProvider()}>Exchange assertion and connect</button></>}
      </section>}
      <p role="status">{message}</p><p>Offline synchronization is not qualified. Existing local drafts are not opened or transmitted.</p>
    </form>}
    <div className="principle"><b>WALK THE ARANYA</b><span>Evidence is not proof of physical outcome or payment authority.</span></div>
  </section></main>
}
