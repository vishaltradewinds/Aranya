"use client"

import {useRef,useState} from "react"
import styles from "../workspace.module.css"

const ORG="synthetic-fi-org", TARGET="synthetic-fi-target"
const ACTIONS={ "synthetic-fi-auth-login-enroll":"ENROLL", "synthetic-fi-auth-login-revoke":"REVOKE", "synthetic-fi-auth-login-reactivate":"REACTIVATE" } as const
type Id=keyof typeof ACTIONS
type Receipt={request_id:Id;action:string;request_digest:string;result_digest:string;before_epoch:number|null;after_epoch:number;executed_at:number}
type Status={request_id:Id;request_digest:string;organization_id:string;target_id:string;target_role:string;action:string;expected_epoch:number|null;current_epoch:number|null;active:boolean;state:string;history:Receipt[];mutation_enabled:false;execution_authorized:false;synthetic:true;production_authorized:false}
const API=process.env.NEXT_PUBLIC_ARANYA_API_URL||"http://localhost:8000"
const hex=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const own=(v:unknown):v is Id=>typeof v==="string"&&Object.prototype.hasOwnProperty.call(ACTIONS,v)
const expected=(id:Id)=>ACTIONS[id]==="ENROLL"?null:ACTIONS[id]==="REVOKE"?0:1
const labels:Record<string,string>={PREPARED:"Prepared — not recorded",RECORDED:"Request recorded — awaiting approval",APPROVED:"Approved — not executed",EXECUTED:"Executed — receipt recorded"}
function validate(value:unknown,id:Id):Status{
  const v=value as Status
  if(!v||v.request_id!==id||v.organization_id!==ORG||v.target_id!==TARGET||v.target_role!=="FOREST_FIELD"||
    v.action!==ACTIONS[id]||v.expected_epoch!==expected(id)||!hex(v.request_digest)||
    !Object.prototype.hasOwnProperty.call(labels,v.state)||v.synthetic!==true||v.production_authorized!==false||
    v.mutation_enabled!==false||v.execution_authorized!==false||!Array.isArray(v.history)||v.history.length>3||
    typeof v.active!=="boolean")throw new Error("Unexpected status")
  if(v.history.some((h,i)=>!h||!own(h.request_id)||h.action!==ACTIONS[h.request_id]||
    expected(h.request_id)!==(i===0?null:i-1)||!hex(h.request_digest)||!hex(h.result_digest)||
    h.before_epoch!==(i===0?null:i-1)||h.after_epoch!==i||!Number.isSafeInteger(h.executed_at)||h.executed_at<0))throw new Error("Unexpected history")
  const last=v.history.at(-1)
  if(v.current_epoch!==(last?.after_epoch??null)||v.active!==(!!last&&last.action!=="REVOKE"))throw new Error("Unexpected identity state")
  const receipt=v.history.find(h=>h.request_id===id)
  if((v.state==="EXECUTED")!==!!receipt||(receipt&&receipt.request_digest!==v.request_digest))throw new Error("Unexpected receipt")
  return v
}
export default function ForestIdentityAdministration(){
  const [id,setId]=useState<Id>("synthetic-fi-auth-login-reactivate")
  const [input,setInput]=useState("")
  const [token,setToken]=useState("")
  const [status,setStatus]=useState<Status|null>(null)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState("")
  const controller=useRef<AbortController|null>(null)
  const seq=useRef(0)
  function clear(){
    seq.current++;controller.current?.abort();controller.current=null
    setInput("");setToken("");setStatus(null);setBusy(false);setError("")
  }
  async function load(credential:string,selected:Id){
    const n=++seq.current
    controller.current?.abort()
    const c=new AbortController();controller.current=c
    setStatus(null);setError("");setBusy(true);setInput("")
    try{
      const u=new URL(API)
      if(!(u.protocol==="https:"||(u.protocol==="http:"&&["localhost","127.0.0.1","[::1]"].includes(u.hostname)))||
        u.username||u.password||u.search||u.hash||u.pathname!=="/")throw new Error("Untrusted origin")
      const query=new URLSearchParams({organization:ORG,target:TARGET})
      const response=await fetch(u.origin+"/fixture/forest/administration/"+selected+"/status?"+query,{
        headers:{Authorization:"Bearer "+credential},cache:"no-store",redirect:"error",credentials:"omit",signal:c.signal})
      if(!response.ok)throw new Error("Unavailable")
      const data=validate(await response.json(),selected)
      if(seq.current!==n)return
      setToken(credential);setStatus(data)
    }catch{
      if(seq.current!==n)return
      setToken("");setStatus(null);setError("Identity status denied or unavailable. Reconnect with a qualified laboratory credential.")
    }finally{if(seq.current===n)setBusy(false)}
  }
  return <main className={styles.shell} data-forest-admin="read-only">
    <header className={styles.header}><p className={styles.eyebrow}>ARANYA / FOREST DEPARTMENT</p><h1>Stakeholder identity administration</h1><p>READ-ONLY QUALIFICATION CANDIDATE · Synthetic identities only · Production authority withheld</p></header>
    <section className={styles.panel} aria-label="Administration connection">
      <p>Connect only to the isolated departmental fixture API. It is not mounted in the normal application. This page cannot record, approve or execute an identity change.</p>
      <form onSubmit={e=>{e.preventDefault();if(input.trim()&&!busy)void load(input.trim(),id)}}>
        <label>Lifecycle request<select value={id} disabled={busy} onChange={e=>{clear();if(own(e.target.value))setId(e.target.value)}}>{Object.entries(ACTIONS).map(([key,action])=><option key={key} value={key}>{action}</option>)}</select></label>
        <label>Administration lab access token<input type="password" autoComplete="off" value={input} maxLength={8192} disabled={busy||!!token} onChange={e=>setInput(e.target.value)}/></label>
        <div className={styles.actions}><button disabled={busy||!!token||!input.trim()}>Connect identity administration</button><button type="button" disabled={!token||busy} onClick={()=>void load(token,id)}>Refresh identity status</button><button type="button" onClick={clear}>Disconnect identity administration</button></div>
      </form>
      {busy&&<p role="status">Verifying current administration scope…</p>}{error&&<p role="alert">{error}</p>}
    </section>
    {status&&<><section className={styles.panel} aria-label="Canonical identity status"><h2>Canonical identity status</h2><p>{status.target_id} · {status.target_role}</p><p>{status.active?"Active":"Inactive"} · Epoch: {status.current_epoch??"Not enrolled"}</p><p>{labels[status.state]}</p><p>Request digest: {status.request_digest}</p><p>Execution authority withheld from this workspace.</p></section>
    <section className={styles.panel} aria-label="Historical lifecycle receipts"><h2>Historical lifecycle receipts</h2>{status.history.length===0?<p>No execution receipts recorded.</p>:status.history.map(h=><article key={h.request_id} className={styles.record}><h3>{h.action}</h3><p>Epoch: {h.before_epoch??"Unbound"} → {h.after_epoch}</p><p>Request: {h.request_id}</p><p>Result digest: {h.result_digest}</p></article>)}</section></>}
    <section className={styles.panel}><a href="/forest">Return to Virtual Operations Centre</a></section>
  </main>
}
