"use client"
import styles from "./workspace.module.css"
import type {Qualification} from "./qualification"

const checkKinds=["ASSET_IDENTITY","INSTALLATION_INSPECTION","CALIBRATION","FUNCTIONAL_TEST","INDEPENDENT_ACCEPTANCE"] as const
type Kind=typeof checkKinds[number]
type Disposition="DECLARED_PASS"|"DECLARED_FAIL"|"DECLARED_NOT_APPLICABLE"
const evidenceKinds:Record<Kind,string[]>={
  ASSET_IDENTITY:["ASSET_RECORD"],INSTALLATION_INSPECTION:["SITE_SURVEY","TEST_REPORT"],
  CALIBRATION:["CALIBRATION"],FUNCTIONAL_TEST:["TEST_REPORT"],INDEPENDENT_ACCEPTANCE:["TEST_REPORT","CERTIFICATE"]
}
type Evidence={kind:string;reference:string;revision:string;source_date:string;document_sha256:string|null}
type Check={kind:Kind;disposition:Disposition;evidence:Evidence|null;reason:string|null}
type Asset={candidate_index:number;serial_number:string;asset_tag:string;declared_firmware:string|null;declaration_date:string;checks:Check[]}
export type Commissioning={basis:Qualification["basis"];assets:Asset[]}
export const emptyCommissioning=(basis:Qualification["basis"]="SYNTHETIC_SCENARIO"):Commissioning=>({basis,assets:[]})
const blankEvidence=(kind:Kind):Evidence=>({kind:evidenceKinds[kind][0],reference:"",revision:"",source_date:"",document_sha256:null})

export default function CommissioningEditor({qualification,value,onChange}:{qualification:Qualification;value:Commissioning;onChange:(v:Commissioning)=>void}){
  const counts=qualification.candidates.map((_,i)=>value.assets.filter(a=>a.candidate_index===i).length)
  const available=qualification.candidates.findIndex((c,i)=>counts[i]<c.quantity)
  const update=(i:number,patch:Partial<Asset>)=>onChange({...value,assets:value.assets.map((a,j)=>i===j?{...a,...patch}:a)})
  function check(i:number,kind:Kind,disposition:string){
    const prior=value.assets[i].checks.filter(x=>x.kind!==kind)
    if(disposition==="")update(i,{checks:prior})
    else if(disposition==="DECLARED_NOT_APPLICABLE"&&kind==="CALIBRATION")update(i,{checks:[...prior,{kind,disposition,reason:"",evidence:null}]})
    else if(disposition==="DECLARED_PASS"||disposition==="DECLARED_FAIL")update(i,{checks:[...prior,{kind,disposition,reason:null,evidence:blankEvidence(kind)}]})
  }
  const patchCheck=(i:number,kind:Kind,patch:Partial<Check>)=>update(i,{checks:value.assets[i].checks.map(x=>x.kind===kind?{...x,...patch}:x)})
  return <details aria-label="Equipment commissioning declarations">
    <summary>Equipment commissioning declarations — optional, unverified</summary>
    <p>Individual equipment declarations only. No installed asset, document, calibration, independent acceptance or operating permission is verified. Candidate edits clear these declarations.</p>
    {value.assets.map((a,i)=><div key={i} className={styles.record} data-commissioning-asset={i}>
      <h4>Equipment instance {i+1}</h4>
      <label>Commissioning candidate<select value={a.candidate_index} onChange={e=>update(i,{candidate_index:Number(e.target.value),serial_number:"",asset_tag:"",declared_firmware:null,declaration_date:"",checks:[]})}>
        {qualification.candidates.map((c,j)=><option key={j} value={j} disabled={j!==a.candidate_index&&counts[j]>=c.quantity}>{j+1} · {c.function} · {c.manufacturer} {c.model}</option>)}
      </select></label>
      <label>Declared serial number<input required maxLength={120} value={a.serial_number} onChange={e=>update(i,{serial_number:e.target.value})}/></label>
      <label>Declared asset tag<input required maxLength={80} value={a.asset_tag} onChange={e=>update(i,{asset_tag:e.target.value})}/></label>
      <label>Declared instance firmware<input maxLength={120} value={a.declared_firmware??""} onChange={e=>update(i,{declared_firmware:e.target.value||null})}/></label>
      <label>Commissioning declaration date<input required type="date" value={a.declaration_date} onChange={e=>update(i,{declaration_date:e.target.value})}/></label>
      {checkKinds.map(kind=>{
        const x=a.checks.find(c=>c.kind===kind),ev=x?.evidence
        return <div className={styles.record} key={kind} data-commissioning-check={kind}>
          <label>{kind.replaceAll("_"," ")} declaration<select value={x?.disposition??""} onChange={e=>check(i,kind,e.target.value)}>
            <option value="">Unknown / not declared</option><option value="DECLARED_PASS">Declared pass — unverified</option><option value="DECLARED_FAIL">Declared fail</option>
            {kind==="CALIBRATION"&&<option value="DECLARED_NOT_APPLICABLE">Declared not applicable — unverified</option>}
          </select></label>
          {x?.disposition==="DECLARED_NOT_APPLICABLE"&&<label>Non-applicability reason<input required maxLength={300} value={x.reason??""} onChange={e=>patchCheck(i,kind,{reason:e.target.value})}/></label>}
          {ev&&<>
            <label>Evidence kind<select value={ev.kind} onChange={e=>patchCheck(i,kind,{evidence:{...ev,kind:e.target.value}})}>{evidenceKinds[kind].map(k=><option key={k}>{k}</option>)}</select></label>
            <label>Instance evidence reference<input required maxLength={300} value={ev.reference} onChange={e=>patchCheck(i,kind,{evidence:{...ev,reference:e.target.value}})}/></label>
            <label>Instance evidence revision<input required maxLength={80} value={ev.revision} onChange={e=>patchCheck(i,kind,{evidence:{...ev,revision:e.target.value}})}/></label>
            <label>Instance evidence date<input required type="date" max={a.declaration_date||undefined} value={ev.source_date} onChange={e=>patchCheck(i,kind,{evidence:{...ev,source_date:e.target.value}})}/></label>
            <label>Declared instance evidence SHA-256<input pattern="[0-9a-f]{64}" maxLength={64} value={ev.document_sha256??""} onChange={e=>patchCheck(i,kind,{evidence:{...ev,document_sha256:e.target.value||null}})}/></label>
          </>}
        </div>
      })}
      <button type="button" onClick={()=>onChange({...value,assets:value.assets.filter((_,j)=>i!==j)})}>Remove equipment instance</button>
    </div>)}
    <button type="button" disabled={available<0||value.assets.length>=100} onClick={()=>onChange({...value,assets:[...value.assets,{candidate_index:available,serial_number:"",asset_tag:"",declared_firmware:null,declaration_date:"",checks:[]}]})}>Add equipment instance</button>
  </details>
}
