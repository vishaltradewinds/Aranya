"use client"

import {useState} from "react"
import styles from "./workspace.module.css"
import type {PreparednessPreviewRequest} from "../../lib/aranya-contracts"

type Preview={
  contract:string;unit_id:string;profile:string;budget_inr:number;
  fixture_sha256:string;input_sha256:string;result_sha256:string;
  source_basis:string;independently_verified:boolean;simulated:boolean;
  persisted:boolean;engineering_approval:boolean;procurement_authorized_inr:number;
  physical_activation_authorized:boolean;
  result:{status:string;synthetic:boolean;planning_only:boolean;authorises_dispatch:boolean;
    authorises_operations:boolean;authorises_procurement:boolean;authorises_conservation_claims:boolean;
    selected?:string[];cost_inr?:number;scenario_assessment?:{worst_case_basis_points:number;
    scenarios:{scenario:string;ready:string[];unserved:string[];coverage_basis_points:number}[]}}
}
const digest=(s:string)=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s)
const percent=(n:number)=>(n/100).toFixed(2)+"%"

export default function PreparednessPanel({unit,request,busy}:{unit:string;request:(body:PreparednessPreviewRequest)=>Promise<Preview>;busy:boolean}){
  const [profile,setProfile]=useState<PreparednessPreviewRequest["profile"]>("central-dry")
  const [budget,setBudget]=useState("2200000")
  const [result,setResult]=useState<Preview|null>(null)
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState("")
  async function calculate(){
    if(loading||busy)return
    setResult(null);setError("")
    const amount=Number(budget)
    if(!budget.trim()||!Number.isSafeInteger(amount)||amount<0||amount>3000000){setError("Enter an integer fictional budget from 0 to 3,000,000 INR.");return}
    setLoading(true)
    try{
      const v=await request({profile,budget_inr:amount})
      if(v.contract!=="ARANYA-SYNTHETIC-PREPAREDNESS/1"||v.unit_id!==unit||v.profile!==profile||v.budget_inr!==amount||
        v.source_basis!=="SERVER_OWNED_FICTIONAL_FIXTURE"||v.simulated!==true||v.persisted!==false||v.independently_verified!==false||
        v.engineering_approval!==false||v.procurement_authorized_inr!==0||v.physical_activation_authorized!==false||
        !digest(v.fixture_sha256)||!digest(v.input_sha256)||!digest(v.result_sha256)||
        v.result?.synthetic!==true||v.result?.planning_only!==true||v.result?.authorises_dispatch!==false||
        v.result?.authorises_operations!==false||v.result?.authorises_procurement!==false||v.result?.authorises_conservation_claims!==false||
        !["INFEASIBLE","OPTIMAL_WITHIN_MODEL"].includes(v.result.status))throw new Error("Unexpected preparedness scope")
      if(v.result.status==="OPTIMAL_WITHIN_MODEL"&&(!Array.isArray(v.result.selected)||!Array.isArray(v.result.scenario_assessment?.scenarios)||
        !Number.isFinite(v.result.cost_inr)||!Number.isFinite(v.result.scenario_assessment?.worst_case_basis_points)))throw new Error("Incomplete planning result")
      setResult(v)
    }catch(e){setError(e instanceof Error?e.message:"Preparedness preview unavailable")}
    finally{setLoading(false)}
  }
  return <section className={styles.panel} aria-label="Synthetic wildfire preparedness planning">
    <h2>Conservation-constrained wildfire preparedness</h2>
    <p>Fictional planning fixtures only. No actual reserve data, equipment quotes, fire prediction, deployment or dispatch authority. Model coverage is not measured detection performance.</p>
    <form onSubmit={e=>{e.preventDefault();void calculate()}}>
      <fieldset disabled={busy||loading}>
        <label>Fictional landscape<select value={profile} onChange={e=>{setProfile(e.target.value);setResult(null);setError("")}}>
          <option value="central-dry">Central dry forest</option><option value="steep-remote">Steep remote terrain</option><option value="community-mosaic">Community mosaic</option>
        </select></label>
        <label>Fictional budget (INR)<input type="number" required min={0} max={3000000} step={1} value={budget} onChange={e=>{setBudget(e.target.value);setResult(null);setError("")}}/></label>
        <button type="submit">{loading?"Evaluating…":"Evaluate synthetic preparedness"}</button>
      </fieldset>
    </form>
    {error&&<p role="alert">{error}</p>}
    {result&&<div className={styles.record} aria-live="polite">
      <h3>{result.result.status==="INFEASIBLE"?"No feasible portfolio within model":"Optimal within fictional model"}</h3>
      {result.result.status==="OPTIMAL_WITHIN_MODEL"&&<>
        <p>Fictional portfolio cost: INR {result.result.cost_inr?.toLocaleString("en-IN")}</p>
        <p>Worst-case weighted readiness: {percent(result.result.scenario_assessment!.worst_case_basis_points)}</p>
        <p>Selected fictional assets: {result.result.selected!.join(", ")}</p>
        <ul>{result.result.scenario_assessment!.scenarios.map(s=><li key={s.scenario}>{s.scenario}: {percent(s.coverage_basis_points)}; ready zones {s.ready.join(", ")||"none"}; unserved {s.unserved.join(", ")||"none"}</li>)}</ul>
      </>}
      <details><summary>Reproducibility references (not signed or independently verified)</summary>
        <p>Fixture: {result.fixture_sha256}</p><p>Input: {result.input_sha256}</p><p>Result: {result.result_sha256}</p>
      </details>
      <p>Non-persistent preview. Procurement authorized: INR 0. Physical activation and dispatch prohibited.</p>
    </div>}
  </section>
}
