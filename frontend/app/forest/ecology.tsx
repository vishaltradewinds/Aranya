"use client"

import {useState} from "react"
import styles from "./workspace.module.css"
import type {EcologyPreviewRequest} from "../../lib/aranya-contracts"

type Report = {
  contract:string;kind:string;site:string;source_sha256:string;content_sha256:string;
  source_basis:string;status:string;method_status:string;method_reference:null;simulated:boolean;
  source_authenticated:boolean;verified:boolean;scientific_validation_verified:boolean;
  credit_eligible:boolean;issuance_authorized:boolean;external_write:boolean;
  external_transfer_authorized:boolean;physical_activation_authorized:boolean;
  result:{stock_tC_per_ha?:number;stock_change_calculated?:boolean;equivalent_soil_mass_applied?:boolean;
    uncertainty_established:boolean;expected_intervals?:number;accepted_intervals?:number;
    coverage_fraction?:number;period_integral_gC_m2?:number|null;status?:string;gap_filled?:boolean;footprint_scaled?:boolean}
}
type Preview = {contract:string;unit_id:string;fixture:string;scope_sha256:string;fixture_basis:string;
  simulated:boolean;persisted:boolean;external_transfer_authorized:boolean;physical_activation_authorized:boolean;report:Report}
const digest=(v:unknown)=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
const number=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v)

export default function EcologyPanel({unit,request,busy}:{unit:string;request:(body:EcologyPreviewRequest)=>Promise<Preview>;busy:boolean}){
  const [fixture,setFixture]=useState<EcologyPreviewRequest["fixture"]>("soil-stock")
  const [result,setResult]=useState<Preview|null>(null)
  const [error,setError]=useState("")
  const [loading,setLoading]=useState(false)
  async function calculate(){
    if(busy||loading)return
    setResult(null);setError("");setLoading(true)
    try{
      const v=await request({fixture})
      const r=v.report
      if(v.contract!=="ARANYA-SYNTHETIC-ECOLOGY-PREVIEW/1"||v.unit_id!==unit||v.fixture!==fixture||
        v.fixture_basis!=="SERVER_OWNED_FICTIONAL_FIXTURE"||v.simulated!==true||v.persisted!==false||
        v.external_transfer_authorized!==false||v.physical_activation_authorized!==false||!digest(v.scope_sha256)||
        r?.contract!=="ARANYA-SYNTHETIC-ECOLOGY-REVIEW/1"||r.site!=="SYN-ecology-demo"||
        r.source_basis!=="UNVERIFIED_SYNTHETIC_FIXTURE"||r.status!=="RESEARCH_ONLY"||
        r.method_status!=="HOLD_NO_APPROVED_METHOD"||r.method_reference!==null||r.simulated!==true||
        r.source_authenticated!==false||r.verified!==false||r.scientific_validation_verified!==false||
        r.credit_eligible!==false||r.issuance_authorized!==false||r.external_write!==false||
        r.external_transfer_authorized!==false||r.physical_activation_authorized!==false||
        !digest(r.source_sha256)||!digest(r.content_sha256)||r.result?.uncertainty_established!==false)
        throw new Error("Unexpected ecological research scope")
      const m=r.result
      if(fixture==="soil-stock"){
        if(r.kind!=="soil_stock"||!number(m.stock_tC_per_ha)||m.stock_tC_per_ha<0||
          m.stock_change_calculated!==false||m.equivalent_soil_mass_applied!==false)throw new Error("Invalid soil review")
      }else{
        if(r.kind!=="flux_review"||m.gap_filled!==false||m.footprint_scaled!==false||
          m.expected_intervals!==2||!number(m.accepted_intervals)||!number(m.coverage_fraction)||
          (fixture==="flux-complete"?(m.coverage_fraction!==1||m.accepted_intervals!==2||
            m.status!=="SYNTHETIC_ARITHMETIC_COMPLETE"||!number(m.period_integral_gC_m2)):
            (m.coverage_fraction!==.5||m.accepted_intervals!==1||m.status!=="HOLD_INCOMPLETE_COVERAGE"||
            m.period_integral_gC_m2!==null)))throw new Error("Invalid flux review")
      }
      setResult(v)
    }catch(e){setError(e instanceof Error?e.message:"Ecological preview unavailable")}
    finally{setLoading(false)}
  }
  const m=result?.report.result
  return <section className={styles.panel} aria-label="Synthetic ecological research">
    <h2>Ecological research and evidence preparation</h2>
    <p>Server-owned fictional data only. Not an approved MRV method, verified sequestration estimate, or carbon credit calculation. No transfer to RupayKg.</p>
    <form onSubmit={e=>{e.preventDefault();void calculate()}}>
      <fieldset disabled={busy||loading}>
        <label>Fictional ecological fixture<select value={fixture} onChange={e=>{setFixture(e.target.value as EcologyPreviewRequest["fixture"]);setResult(null);setError("")}}>
          <option value="soil-stock">Soil stock</option><option value="flux-complete">Complete flux intervals</option><option value="flux-incomplete">Incomplete flux intervals</option>
        </select></label>
        <button type="submit">{loading?"Evaluating…":"Evaluate ecological fixture"}</button>
      </fieldset>
    </form>
    {error&&<p role="alert">{error}</p>}
    {result&&m&&<div className={styles.record} aria-live="polite">
      <h3>Research only — method approval HOLD</h3>
      {result.report.kind==="soil_stock"?<p>Illustrative soil stock: {m.stock_tC_per_ha?.toFixed(2)} tC/ha</p>:<>
        <p>Interval coverage: {((m.coverage_fraction??0)*100).toFixed(0)}%</p>
        <p>Period integral: {number(m.period_integral_gC_m2)?m.period_integral_gC_m2.toFixed(6)+" gC/m²":"Unavailable — incomplete coverage"}</p>
      </>}
      <details><summary>Research content references (not authenticated custody)</summary>
        <p>Source: {result.report.source_sha256}</p><p>Content: {result.report.content_sha256}</p><p>Scope: {result.scope_sha256}</p>
      </details>
      <p>Non-persistent preview. Credit eligibility, issuance and external transfer not authorized.</p>
    </div>}
  </section>
}
