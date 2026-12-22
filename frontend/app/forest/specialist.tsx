"use client"
import {useState} from "react"
import styles from "./workspace.module.css"
import type {SpecialistTriageContract,SpatialAssessmentContract,AdvisoryTaskHistoryContract,AdvisoryTaskEventContract,SpecialistReviewCodeContract} from "../../lib/aranya-contracts"

const labels = {
  INDEPENDENT_OBSERVATION_REVIEW: "Independent observation review required",
  CREDENTIAL_REVIEW: "Device credential review required",
  MEASUREMENT_QUALITY_REVIEW: "Measurement quality review required",
  EVIDENCE_COVERAGE_REVIEW: "Evidence coverage review required",
  NUMERIC_EVIDENCE_UNAVAILABLE: "Numeric evidence unavailable",
  SCIENTIFIC_METHOD_NOT_APPROVED: "Scientific method not approved",
} as const
type Code = keyof typeof labels
type Guidance = Pick<SpecialistTriageContract,"mandatory_review_codes"|"deterministic_first"|"source_manifest_sha256">
type Item = {id:string;label:string}
type TaskEvent=Pick<AdvisoryTaskEventContract,"event_no"|"state"|"attempt"|"recorded_at"|"report_sha256">
type TaskHistory={state:AdvisoryTaskHistoryContract["state"];events:TaskEvent[]}
const taskStates=['QUEUED','RUNNING','RETRY_READY','ESCALATED','COMPLETED']
function validateHistory(value:unknown,unit:string,set:string,run:string):TaskHistory {
  if(!value||typeof value!=="object")throw new Error('Missing task history')
  const h=value as AdvisoryTaskHistoryContract
  if(h.contract!=='ARANYA-ADVISORY-TASK-HISTORY/1'||h.unit_id!==unit||h.set_id!==set||h.run!==run||h.simulated!==true||h.operational_incident!==false||h.physical_activation_authorized!==false||!Array.isArray(h.events)||h.events.length>7)throw new Error('Unexpected task history')
  const events:TaskEvent[]=h.events.map((e:AdvisoryTaskEventContract,i:number)=>{
    const complete=e.state==="COMPLETED"
    const running=e.state==="RUNNING"
    if(!e||e.event_no!==i+1||!taskStates.includes(e.state)||!Number.isInteger(e.attempt)||e.attempt<0||e.attempt>3||
      typeof e.recorded_at!=='string'||e.recorded_at.length>40||
      (e.lease_until!==null&&(typeof e.lease_until!=="string"||e.lease_until.length>40))||
      (complete?(!e.algorithm||!/^[0-9a-f]{64}$/.test(e.source_sha256??"")||!/^[0-9a-f]{64}$/.test(e.report_sha256??"")):
        (e.algorithm!==null||e.source_sha256!==null||e.report_sha256!==null))||
      (running?typeof e.lease_until!=="string":e.lease_until!==null))throw new Error('Invalid event')
    return {event_no:e.event_no,state:e.state,attempt:e.attempt,recorded_at:e.recorded_at,report_sha256:e.report_sha256}
  })
  if(h.state!==(events.length?events[events.length-1].state:'NO_RECORDED_TASK'))throw new Error('Invalid task state')
  return {state:h.state,events}
}

function validate(value:unknown, set:string, run:string):Guidance {
  if (!value || typeof value!=="object") throw new Error("Missing assessment")
  const a=value as SpatialAssessmentContract, g=a.specialist_triage
  if(a.set_id!==set || a.run!==run || a.simulated!==true || a.physical_activation_authorized!==false ||
      a.operational_incident!==false || !g || g.contract!=="ARANYA-SPECIALIST-TRIAGE/1" ||
      g.simulated!==true || g.human_authority_required!==true || g.danger_score!==null ||
      g.physical_activation_authorized!==false || g.operational_incident!==false ||
      g.model_status!=="DISABLED" || g.model_suggestion!==null ||
      typeof g.source_manifest_sha256!=="string" || !/^[a-f0-9]{64}$/.test(g.source_manifest_sha256) ||
      g.source_manifest_sha256!==a.advisory?.source_manifest_sha256 ||
      !Array.isArray(g.mandatory_review_codes) || g.mandatory_review_codes.length<1 ||
      g.mandatory_review_codes.length>6 || new Set(g.mandatory_review_codes).size!==g.mandatory_review_codes.length ||
      !g.mandatory_review_codes.every((code:unknown)=>typeof code==="string" && Object.prototype.hasOwnProperty.call(labels,code)) ||
      !g.mandatory_review_codes.includes("SCIENTIFIC_METHOD_NOT_APPROVED") ||
      g.deterministic_first!==g.mandatory_review_codes[0]) throw new Error("Unverified guidance")
  return {mandatory_review_codes:g.mandatory_review_codes,deterministic_first:g.deterministic_first,source_manifest_sha256:g.source_manifest_sha256}
}

export default function SpecialistPanel({unit,items,request,historyRequest,busy}:{unit:string;items:Item[];request:(set:string,run:string)=>Promise<SpatialAssessmentContract>;historyRequest:(set:string,run:string)=>Promise<AdvisoryTaskHistoryContract>;busy:boolean}){
  const [set,setSet]=useState("")
  const [run,setRun]=useState("")
  const [guidance,setGuidance]=useState<Guidance|null>(null)
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState(false)
  const [history,setHistory]=useState<TaskHistory|null>(null)
  const [historyError,setHistoryError]=useState(false)
  async function loadHistory(){
    setHistory(null);setHistoryError(false);setLoading(true)
    try{setHistory(validateHistory(await historyRequest(set,run),unit,set,run))}
    catch{setHistoryError(true)}finally{setLoading(false)}
  }
  async function load(){
    setGuidance(null);setError(false);setLoading(true)
    try{setGuidance(validate(await request(set,run),set,run))}
    catch{setError(true)}
    finally{setLoading(false)}
  }
  return <section className={styles.panel} data-specialist-workspace="true" aria-label="Synthetic specialist review">
    <h2>Specialist review guidance</h2>
    <p>Read-only synthetic evidence review. Local model disabled. Not a fire prediction, statutory decision or physical activation instruction.</p>
    <label>Assessment set<select value={set} onChange={e=>{setSet(e.target.value);setGuidance(null);setError(false);setHistory(null);setHistoryError(false)}} disabled={busy||loading}>
      <option value="">Select accessible set</option>{items.map(x=><option key={x.id} value={x.id}>{x.label} ({x.id})</option>)}
    </select></label>
    <label>Assessment run identifier<input value={run} maxLength={20} onChange={e=>{setRun(e.target.value);setGuidance(null);setError(false);setHistory(null);setHistoryError(false)}} disabled={busy||loading}/></label>
    <button type="button" disabled={busy||loading||!items.some(x=>x.id===set)||!/^[a-z0-9-]{1,20}$/.test(run)} onClick={()=>void load()}>Load specialist guidance</button>
    <button type="button" disabled={busy||loading||!items.some(x=>x.id===set)||!/^[a-z0-9-]{1,20}$/.test(run)} onClick={()=>void loadHistory()}>Load my task history</button>
    {historyError&&<p role="status">Task history unavailable or not granted.</p>}
    {history&&<div data-task-history="true"><h3>My recorded simulation tasks</h3><p>State: {history.state}</p>{!history.events.length?<p>No recorded task for this scope.</p>:<ol>{history.events.map(e=><li key={e.event_no}>{e.state} · attempt {e.attempt} · {e.recorded_at}{e.report_sha256&&<> · Receipt <code>{e.report_sha256.slice(0,12)}…</code></>}</li>)}</ol>}<p>Read-only history; no scheduling or operational authority.</p></div>}
    {loading&&<p role="status">Loading scoped assessment…</p>}
    {error&&<p role="status">Specialist guidance unavailable or not granted. No safety assumption.</p>}
    {guidance&&<div data-specialist-guidance="true" aria-live="polite">
      <h3>Mandatory human review</h3>
      <ul>{guidance.mandatory_review_codes.map(code=><li key={code}>{labels[code]}</li>)}</ul>
      <p>Evidence manifest: <code>{guidance.source_manifest_sha256.slice(0,12)}…</code></p>
      <p>Physical and statutory authority: HOLD — not verified.</p>
    </div>}
  </section>
}
