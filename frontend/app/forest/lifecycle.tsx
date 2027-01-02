"use client"
import styles from "./workspace.module.css"
import type {Qualification} from "./qualification"
import type {LifecycleTaskPlanContract,LifecyclePlanRequest} from "../../lib/aranya-contracts"

const tasks=[["COMMISSIONING","Commissioning"],["CALIBRATION","Calibration"],["INSPECTION","Inspection"],["PREVENTIVE_SERVICE","Preventive service"],["WARRANTY_REVIEW","Warranty review"],["REPLACEMENT_REVIEW","Replacement review"]] as const satisfies readonly (readonly [LifecycleTaskPlanContract["kind"],string])[]
type TaskKind=LifecycleTaskPlanContract["kind"]
type Task=LifecycleTaskPlanContract
export type Lifecycle=LifecyclePlanRequest
export const emptyLifecycle=():Lifecycle=>({planning_date:"",candidates:[]})
export default function LifecycleEditor({qualification,value,onChange}:{qualification:Qualification;value:Lifecycle;onChange:(v:Lifecycle)=>void}){
  function change(index:number,kind:TaskKind,patch:Partial<Task>){
    const current=value.candidates.find(x=>x.candidate_index===index)
    const before=current?.tasks.find(t=>t.kind===kind)??{kind,target_date:null,evidence_index:null,responsibility:null}
    const next={...before,...patch,kind}
    const existing=(current?.tasks??[]).filter(t=>t.kind!==kind)
    const updated=next.target_date!==null||next.evidence_index!==null||next.responsibility!==null?[...existing,next]:existing
    const candidates=value.candidates.filter(c=>c.candidate_index!==index)
    if(updated.length)candidates.push({candidate_index:index,tasks:updated})
    onChange({...value,candidates})
  }
  return <details><summary>Asset lifecycle planning — optional, unverified</summary>
    <p>Candidate cohorts only, not installed assets. Enter explicitly declared target dates and responsibilities. No automatic OEM interval, warranty validity or completed maintenance is inferred. Editing qualification resets this plan.</p>
    <label>Lifecycle planning date<input type="date" required={value.candidates.length>0} value={value.planning_date} onChange={e=>onChange({...value,planning_date:e.target.value})}/></label>
    {qualification.candidates.map((candidate,index)=><details key={index} className={styles.record} data-lifecycle-candidate={index}>
      <summary>Candidate {index+1}: {candidate.function} · {candidate.manufacturer} {candidate.model}</summary>
      {tasks.map(([kind,label])=>{
        const t=value.candidates.find(c=>c.candidate_index===index)?.tasks.find(t=>t.kind===kind)
        return <div className={styles.record} key={kind}>
          <strong>{label}</strong>
          <label>{label} target date<input type="date" value={t?.target_date??""} onChange={e=>change(index,kind,{target_date:e.target.value||null})}/></label>
          <label>{label} responsible role or team<input maxLength={80} value={t?.responsibility??""} onChange={e=>change(index,kind,{responsibility:e.target.value||null})}/></label>
          <label>{label} declared evidence reference<select value={t?.evidence_index??""} onChange={e=>change(index,kind,{evidence_index:e.target.value===""?null:Number(e.target.value)})}>
            <option value="">Unknown / not referenced</option>{candidate.evidence.map((ev,i)=><option key={i} value={i}>{ev.kind} · {ev.reference}</option>)}
          </select></label>
        </div>
      })}
    </details>)}
  </details>
}
