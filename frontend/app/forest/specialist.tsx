"use client"
import {useState} from "react"
import styles from "./workspace.module.css"

const labels = {
  INDEPENDENT_OBSERVATION_REVIEW: "Independent observation review required",
  CREDENTIAL_REVIEW: "Device credential review required",
  MEASUREMENT_QUALITY_REVIEW: "Measurement quality review required",
  EVIDENCE_COVERAGE_REVIEW: "Evidence coverage review required",
  NUMERIC_EVIDENCE_UNAVAILABLE: "Numeric evidence unavailable",
  SCIENTIFIC_METHOD_NOT_APPROVED: "Scientific method not approved",
} as const
type Code = keyof typeof labels
type Guidance = {mandatory_review_codes:Code[];deterministic_first:Code;source_manifest_sha256:string}
type Item = {id:string;label:string}

function validate(value:unknown, set:string, run:string):Guidance {
  if (!value || typeof value!=="object") throw new Error("Missing assessment")
  const a=value as Record<string,any>, g=a.specialist_triage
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

export default function SpecialistPanel({items,request,busy}:{items:Item[];request:(set:string,run:string)=>Promise<unknown>;busy:boolean}){
  const [set,setSet]=useState("")
  const [run,setRun]=useState("")
  const [guidance,setGuidance]=useState<Guidance|null>(null)
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState(false)
  async function load(){
    setGuidance(null);setError(false);setLoading(true)
    try{setGuidance(validate(await request(set,run),set,run))}
    catch{setError(true)}
    finally{setLoading(false)}
  }
  return <section className={styles.panel} data-specialist-workspace="true" aria-label="Synthetic specialist review">
    <h2>Specialist review guidance</h2>
    <p>Read-only synthetic evidence review. Local model disabled. Not a fire prediction, statutory decision or physical activation instruction.</p>
    <label>Assessment set<select value={set} onChange={e=>{setSet(e.target.value);setGuidance(null);setError(false)}} disabled={busy||loading}>
      <option value="">Select accessible set</option>{items.map(x=><option key={x.id} value={x.id}>{x.label} ({x.id})</option>)}
    </select></label>
    <label>Assessment run identifier<input value={run} maxLength={20} onChange={e=>{setRun(e.target.value);setGuidance(null);setError(false)}} disabled={busy||loading}/></label>
    <button type="button" disabled={busy||loading||!items.some(x=>x.id===set)||!/^[a-z0-9-]{1,20}$/.test(run)} onClick={()=>void load()}>Load specialist guidance</button>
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
