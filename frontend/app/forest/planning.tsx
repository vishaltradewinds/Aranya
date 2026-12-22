"use client"

import {useState} from "react"
import styles from "./workspace.module.css"
import QualificationEditor,{type Qualification,type OfflineCatalog,eligibleDiagnostic} from "./qualification"
import LifecycleEditor,{type Lifecycle,emptyLifecycle} from "./lifecycle"
import CommissioningEditor,{type Commissioning,emptyCommissioning} from "./commissioning"
import type {SiteDesignLoadLine,SiteDesignRequest,DossierDraftRequest} from "../../lib/aranya-contracts"

const equipment=["Visible / thermal imaging","Weather station","Environmental instrument","Industrial edge","Industrial I/O","Cellular backhaul","LoRaWAN","Solar generation","Charge controller","Battery storage","DC energy monitoring","Enclosure and mounts","Electrical protection","Installation accessories"]
const fields=[["quantity","Required count",1],["existing_quantity","Reusable count",1],["watts_per_unit","Load W per unit","any"],["hours_per_day","Hours/day","any"],["unit_cost_inr","New unit cost INR","any"],["annual_maintenance_inr_per_unit","Annual service INR/unit","any"]] as const
const parameters=[["conversion_efficiency","Conversion efficiency (0–1)"],["autonomy_days","Battery autonomy days"],["battery_usable_fraction","Usable battery fraction (0–1)"],["battery_derating_fraction","Battery derating (0–1)"],["battery_nominal_voltage_v","Nominal voltage V"],["worst_month_sun_hours","Worst-month sun hours/day"],["pv_system_efficiency","PV efficiency (0–1)"],["telemetry_events_per_day","Events/day"],["bytes_per_event","Bytes/event"],["outage_days","Outage days"],["telemetry_overhead_factor","Telemetry overhead factor"],["video_stream_count","Video streams"],["video_bitrate_kbps_per_stream","Video kbps/stream"],["video_recording_hours_per_day","Video hours/day"],["video_retention_days","Video retention days"],["installation_inr","Installation INR"],["annual_connectivity_inr","Annual connectivity INR"],["annual_service_inr","Annual service INR"],["annual_other_inr","Other annual INR"],["analysis_years","Analysis years"]] as const
const resultFields=[["daily_load_wh","Equipment energy Wh/day"],["daily_source_wh","Source energy Wh/day"],["battery_rated_wh","Rated battery Wh"],["battery_rated_ah","Rated battery Ah"],["pv_minimum_model_wp","Indicative PV Wp"],["telemetry_outage_storage_bytes","Outage storage bytes"],["video_retention_storage_bytes","Video storage bytes"],["average_transmitted_bps","Average link bps"],["peak_link_capacity_bps","Peak link bps"],["peak_power_w","Peak electrical W"],["incremental_capex_inr","Incremental CAPEX INR"],["annual_opex_inr","Annual OPEX INR"],["undiscounted_partial_lifecycle_cost_inr","Partial lifecycle cost INR"]] as const
type Result={offline_interoperability:OfflineCatalog;unit_id:string;input_sha256:string;site_reference:string;simulated:boolean;persisted:boolean;engineering_approval:boolean;procurement_authorized_inr:number;physical_activation_authorized:boolean;equipment:{function:string;quantity:number|null;existing_quantity:number|null;new_quantity:number|null;incremental_equipment_inr:number|null}[];missing_equipment_functions:string[];cost_exclusions:string[]} & Record<string,unknown>
const format=(v:unknown)=>typeof v==="number"&&Number.isFinite(v)?v.toLocaleString("en-IN",{maximumFractionDigits:3}):"Unknown"

export default function PlanningPanel({unit,request,save,busy}:{unit:string;request:(body:SiteDesignRequest)=>Promise<Result>;save:(body:DossierDraftRequest)=>Promise<void>;busy:boolean}){
  const [site,setSite]=useState("VIRTUAL-PLANNING")
  const [basis,setBasis]=useState<SiteDesignRequest["input_basis"]>("SYNTHETIC_SCENARIO")
  const [values,setValues]=useState<Record<string,string>>({})
  const [video,setVideo]=useState("")
  const [result,setResult]=useState<Result|null>(null)
  const [snapshotInput,setSnapshotInput]=useState<SiteDesignRequest|null>(null)
  const [qualification,setQualification]=useState<Qualification>({basis:"SYNTHETIC_SCENARIO",candidates:[]})
  const [diagnosticIndices,setDiagnosticIndices]=useState<number[]>([])
  const [lifecycle,setLifecycle]=useState<Lifecycle>(emptyLifecycle)
  const [commissioning,setCommissioning]=useState<Commissioning>(emptyCommissioning)
  const editQualification=(next:Qualification)=>{setQualification(next);setDiagnosticIndices([]);setLifecycle(emptyLifecycle());setCommissioning(emptyCommissioning(next.basis))}
  const [reference,setReference]=useState("")
  const [purpose,setPurpose]=useState("Synthetic engineering planning")
  const [sets,setSets]=useState("")
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState("")
  const change=(key:string,value:string)=>{setValues(old=>({...old,[key]:value}));setResult(null);setError("")}
  const number=(key:string)=>values[key]?.trim()?Number(values[key]):null
  async function calculate(){
    setResult(null);setSnapshotInput(null);setQualification({basis:"SYNTHETIC_SCENARIO",candidates:[]});setDiagnosticIndices([]);setLifecycle(emptyLifecycle());setCommissioning(emptyCommissioning());setError("");setLoading(true)
    try{
      const lines:SiteDesignLoadLine[]=equipment.flatMap((_,i)=>{
        const code="EQ"+String(i+1).padStart(2,"0")
        const q=number(code+"quantity"), existing=number(code+"existing_quantity")
        if(q===null&&existing===null&&fields.every(([key])=>number(code+key)===null))return []
        if(q===null||existing===null)throw new Error("Enter required and reusable counts together, or leave the equipment function unknown.")
        if(!Number.isSafeInteger(q)||!Number.isSafeInteger(existing)||existing>q)throw new Error("Equipment counts must be whole numbers and reusable count cannot exceed required count.")
        return [{function:code,quantity:q,existing_quantity:existing,watts_per_unit:number(code+"watts_per_unit"),hours_per_day:number(code+"hours_per_day"),unit_cost_inr:number(code+"unit_cost_inr"),annual_maintenance_inr_per_unit:number(code+"annual_maintenance_inr_per_unit")}]
      })
      const input:SiteDesignRequest={
        site_reference:site,input_basis:basis,equipment:lines,
        conversion_efficiency:number("conversion_efficiency"),
        autonomy_days:number("autonomy_days"),
        battery_usable_fraction:number("battery_usable_fraction"),
        battery_derating_fraction:number("battery_derating_fraction"),
        battery_nominal_voltage_v:number("battery_nominal_voltage_v"),
        worst_month_sun_hours:number("worst_month_sun_hours"),
        pv_system_efficiency:number("pv_system_efficiency"),
        telemetry_events_per_day:number("telemetry_events_per_day"),
        bytes_per_event:number("bytes_per_event"),
        outage_days:number("outage_days"),
        telemetry_overhead_factor:number("telemetry_overhead_factor"),
        video_stream_count:number("video_stream_count"),
        video_bitrate_kbps_per_stream:number("video_bitrate_kbps_per_stream"),
        video_recording_hours_per_day:number("video_recording_hours_per_day"),
        video_retention_days:number("video_retention_days"),
        video_transmit:video===""?null:video==="yes",
        installation_inr:number("installation_inr"),
        annual_connectivity_inr:number("annual_connectivity_inr"),
        annual_service_inr:number("annual_service_inr"),
        annual_other_inr:number("annual_other_inr"),
        analysis_years:number("analysis_years")
      }
      const response=await request(input)
      if(response.unit_id!==unit||response.site_reference!==site||response.simulated!==true||response.persisted!==false||response.engineering_approval!==false||response.procurement_authorized_inr!==0||response.physical_activation_authorized!==false)throw new Error("Unexpected planning scope")
      if(response.offline_interoperability?.contract!=="ARANYA-ASU-OEM-INTEROPERABILITY/1"||response.offline_interoperability.physical_activation_authorized!==false||!Array.isArray(response.offline_interoperability.profiles))throw new Error("Offline profile registry unavailable")
      setResult(response);setSnapshotInput(input)
    }catch(e){setError(e instanceof Error?e.message:"Calculation unavailable")}
    finally{setLoading(false)}
  }
  return <section className={styles.panel} aria-label="ASU engineering planning">
    <h2>ASU engineering and commercial planning</h2>
    <p>Indicative calculations only. Use a fictional reference for Pench, Kanha, Bandhavgarh or another pilot. Blank means unknown; enter zero only when explicitly not required. No verified site measurements or OEM quotes are prefilled.</p>
    <form onSubmit={e=>{e.preventDefault();void calculate()}}>
      <fieldset disabled={busy||loading}>
        <label>Virtual design reference<input required pattern={"VIRTUAL-[A-Za-z0-9_\\-]{1,80}"} maxLength={88} value={site} onChange={e=>{setSite(e.target.value);setResult(null)}}/></label>
        <label>Input basis<select value={basis} onChange={e=>{setBasis(e.target.value as SiteDesignRequest["input_basis"]);setResult(null)}}><option value="SYNTHETIC_SCENARIO">Synthetic scenario</option><option value="UNVERIFIED_PLANNING_INPUT">Unverified planning input</option></select></label>
        <details><summary>Equipment quantities, reuse, energy and costs — 14 functions</summary>{equipment.map((name,i)=>{
          const code="EQ"+String(i+1).padStart(2,"0")
          return <div className={styles.record} key={code}><strong>{code} — {name}</strong>{fields.map(([key,label,step])=><label key={key}>{label}<input type="number" min={0} step={step} value={values[code+key]??""} onChange={e=>change(code+key,e.target.value)}/></label>)}</div>
        })}</details>
        <details><summary>Power, storage, network and cost assumptions</summary>{parameters.map(([key,label])=><label key={key}>{label}<input type="number" min={0} step="any" value={values[key]??""} onChange={e=>change(key,e.target.value)}/></label>)}
        <label>Video transmission<select value={video} onChange={e=>{setVideo(e.target.value);setResult(null)}}><option value="">Unknown</option><option value="yes">Transmit</option><option value="no">Local only</option></select></label></details>
        <button>{loading?"Calculating…":"Calculate indicative design"}</button>
      </fieldset>
    </form>
    {error&&<p role="alert">{error}</p>}
    {result&&<div className={styles.record} aria-live="polite"><h3>Indicative design — not approved</h3><p>Input digest: <code>{result.input_sha256}</code></p>
      {resultFields.map(([key,label])=><p key={key}>{label}: <strong>{format(result[key])}</strong></p>)}
      <h3>Equipment quantities</h3>{result.equipment.map(x=><p key={x.function}>{x.function}: required {format(x.quantity)} · reusable {format(x.existing_quantity)} · new {format(x.new_quantity)} · incremental INR {format(x.incremental_equipment_inr)}</p>)}
      <p>Unspecified functions: {result.missing_equipment_functions.join(", ")||"None"}</p>
      <p>Cost exclusions: {result.cost_exclusions.join(", ")}.</p><p>Preview only; not persisted. Procurement and field activation remain on hold.</p>
      {snapshotInput&&<form onSubmit={e=>{e.preventDefault();void save({request_key:reference,virtual_site:result.site_reference,purpose,virtual_sets:Number(sets),engineering_input:snapshotInput,engineering_input_sha256:result.input_sha256,...(qualification.candidates.length?{qualification_input:qualification}:{}),...(diagnosticIndices.length?{diagnostic_candidate_indices:diagnosticIndices}:{}),...(lifecycle.candidates.length?{lifecycle_input:lifecycle}:{}),...(commissioning.assets.length?{commissioning_input:commissioning}:{})} satisfies DossierDraftRequest)}}>
        <h3>Record engineering draft</h3>
        <fieldset disabled={busy||loading}>
          <QualificationEditor rows={result.equipment} value={qualification} onChange={editQualification} catalog={result.offline_interoperability}/>
          {basis==="SYNTHETIC_SCENARIO"&&qualification.basis==="SYNTHETIC_SCENARIO"&&<fieldset><legend>Offline software diagnostic suite (optional)</legend><p>Run server-generated protocol fixtures for matching declared candidates only. Zero physical units tested. Editing a candidate clears selections.</p>
            {qualification.candidates.map((candidate,i)=>{
              const supported=eligibleDiagnostic(candidate,result.offline_interoperability)
              const conflicting=diagnosticIndices.some(j=>j!==i&&qualification.candidates[j]?.function===candidate.function)
              return <label key={i}><input type="checkbox" checked={diagnosticIndices.includes(i)} disabled={!supported||conflicting||(!diagnosticIndices.includes(i)&&diagnosticIndices.length>=5)} onChange={e=>setDiagnosticIndices(old=>e.target.checked?[...old,i]:old.filter(j=>j!==i))}/>Run offline fixture for candidate {i+1} ({candidate.function})</label>
            })}
          </fieldset>}
          {!!qualification.candidates.length&&<LifecycleEditor qualification={qualification} value={lifecycle} onChange={setLifecycle}/>}
          {!!qualification.candidates.length&&<CommissioningEditor qualification={qualification} value={commissioning} onChange={setCommissioning}/>}
          <label>Unique dossier request reference<input required maxLength={80} value={reference} onChange={e=>setReference(e.target.value)}/></label>
          <label>Purpose<textarea required maxLength={500} value={purpose} onChange={e=>setPurpose(e.target.value)}/></label>
          <label>Explicit virtual set count<input required type="number" min={0} max={100} step={1} value={sets} onChange={e=>setSets(e.target.value)}/></label>
          <button disabled={!reference.trim()||!purpose.trim()||sets===""}>Save design as draft dossier</button>
        </fieldset>
      </form>}
    </div>}
  </section>
}
