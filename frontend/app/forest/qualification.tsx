"use client"
import styles from "./workspace.module.css"

const kinds=["CATALOGUE","MANUAL","INTERFACE_PROFILE","CERTIFICATE","CALIBRATION","GOLDEN_SAMPLE","TEST_REPORT","QUOTE","VENDOR_AUTHORIZATION","ASSET_RECORD","SITE_SURVEY"] as const
type Evidence={kind:typeof kinds[number];reference:string;revision:string;source_date:string;document_sha256:string|null}
type Candidate={function:string;manufacturer:string;model:string;sku:string|null;firmware:string|null;origin_declaration:string|null;quantity:number;acquisition:"EXISTING_ASSET"|"NEW_CANDIDATE";interface_profile:string|null;certification_applicability:"UNKNOWN"|"DECLARED_APPLICABLE"|"DECLARED_NOT_APPLICABLE";applicability_reason:string|null;evidence:Evidence[]}
export type Qualification={basis:"SYNTHETIC_SCENARIO"|"UNVERIFIED_DECLARATION";candidates:Candidate[]}
export type OfflineCatalog={contract:string;physical_activation_authorized:boolean;profiles:{profile:string;equipment_function:string;manufacturer:string;model:string;interface:string;component_only:boolean;physical_acceptance_verified:boolean}[]}
export function eligibleDiagnostic(candidate:Candidate,catalog:OfflineCatalog){
  return catalog.profiles.some(p=>p.physical_acceptance_verified===false&&p.equipment_function===candidate.function&&p.profile===candidate.interface_profile&&p.manufacturer.toLowerCase()===candidate.manufacturer.trim().toLowerCase()&&p.model.toLowerCase()===candidate.model.trim().toLowerCase())
}
type DesignRow={function:string;quantity:number|null;existing_quantity:number|null;new_quantity:number|null}
const fields=[["manufacturer","Manufacturer",true],["model","Exact model",true],["sku","Exact SKU",false],["firmware","Firmware version",false],["origin_declaration","Country / origin declaration",false],["interface_profile","Interface profile reference",false]] as const
const emptyEvidence=():Evidence=>({kind:"MANUAL",reference:"",revision:"",source_date:"",document_sha256:null})
const newCandidate=(row:DesignRow):Candidate=>({function:row.function,manufacturer:"",model:"",sku:null,firmware:null,origin_declaration:null,quantity:1,acquisition:(row.new_quantity??0)>0?"NEW_CANDIDATE":"EXISTING_ASSET",interface_profile:null,certification_applicability:"UNKNOWN",applicability_reason:null,evidence:[]})

export default function QualificationEditor({rows,value,onChange,catalog}:{rows:DesignRow[];value:Qualification;onChange:(value:Qualification)=>void;catalog:OfflineCatalog}){
  const eligible=rows.filter(r=>r.quantity!==null&&r.quantity>0)
  const update=(i:number,patch:Partial<Candidate>)=>onChange({...value,candidates:value.candidates.map((x,j)=>j===i?{...x,...patch}:x)})
  return <details aria-label="OEM qualification declarations">
    <summary>OEM qualification declarations — optional, unverified</summary>
    <p>Declare exact equipment candidates and document references. No document is retrieved or verified by entering a reference or checksum. Certification, quotations, field validation and purchase remain on hold.</p>
    <label>Qualification basis<select value={value.basis} onChange={e=>onChange({...value,basis:e.target.value as Qualification["basis"]})}><option value="SYNTHETIC_SCENARIO">Synthetic scenario</option><option value="UNVERIFIED_DECLARATION">Unverified declaration</option></select></label>
    {eligible.length===0&&<p>Calculate a design with explicit positive quantities before adding candidates.</p>}
    {value.candidates.map((candidate,i)=>{
      const row=eligible.find(x=>x.function===candidate.function)
      const used=value.candidates.reduce((sum,x,j)=>sum+(j!==i&&x.function===candidate.function&&x.acquisition===candidate.acquisition?x.quantity:0),0)
      const capacity=Math.max(0,(candidate.acquisition==="EXISTING_ASSET"?row?.existing_quantity:row?.new_quantity)??0)-used
      return <div className={styles.record} key={i} data-oem-candidate={i}>
        <h4>Candidate {i+1}</h4>
        <label>Equipment function<select value={candidate.function} onChange={e=>{const next=eligible.find(x=>x.function===e.target.value);if(next)update(i,{function:next.function,acquisition:newCandidate(next).acquisition,quantity:1})}}>{eligible.map(x=><option value={x.function} key={x.function}>{x.function}</option>)}</select></label>
        <label>Acquisition<select value={candidate.acquisition} onChange={e=>update(i,{acquisition:e.target.value as Candidate["acquisition"]})}><option value="NEW_CANDIDATE">New candidate</option><option value="EXISTING_ASSET">Existing asset</option></select></label>
        <label>Candidate quantity<input required type="number" min={1} max={Math.max(0,capacity)} step={1} value={Number.isFinite(candidate.quantity)?candidate.quantity:""} onChange={e=>update(i,{quantity:e.target.value===""?NaN:Number(e.target.value)})}/></label>
        <p>Remaining allocation for this candidate: {Math.max(0,capacity)}.</p>
        {fields.map(([key,label,required])=><label key={key}>{label}<input required={required} maxLength={120} value={candidate[key]??""} onChange={e=>update(i,{[key]:required?e.target.value:e.target.value||null})}/></label>)}
        {catalog.profiles.filter(p=>p.equipment_function===candidate.function&&p.physical_acceptance_verified===false).map(p=><div key={p.profile}><p>{p.manufacturer} {p.model} · {p.interface}{p.component_only?" · Component only":""}</p><button type="button" onClick={()=>update(i,{manufacturer:p.manufacturer,model:p.model,interface_profile:p.profile,sku:null,firmware:null,evidence:[],origin_declaration:null,certification_applicability:"UNKNOWN",applicability_reason:null})}>Use documented offline profile</button></div>)}
        <label>Certification applicability<select value={candidate.certification_applicability} onChange={e=>update(i,{certification_applicability:e.target.value as Candidate["certification_applicability"]})}><option value="UNKNOWN">Unknown</option><option value="DECLARED_APPLICABLE">Declared applicable</option><option value="DECLARED_NOT_APPLICABLE">Declared not applicable</option></select></label>
        <label>Applicability reason<textarea required={candidate.certification_applicability!=="UNKNOWN"} maxLength={300} value={candidate.applicability_reason??""} onChange={e=>update(i,{applicability_reason:e.target.value||null})}/></label>
        {candidate.evidence.map((ev,j)=>{
          const edit=(patch:Partial<Evidence>)=>update(i,{evidence:candidate.evidence.map((x,k)=>k===j?{...x,...patch}:x)})
          return <div className={styles.record} key={j} data-oem-evidence={j}>
            <label>Evidence type<select value={ev.kind} onChange={e=>edit({kind:e.target.value as Evidence["kind"]})}>{kinds.map(k=><option key={k}>{k}</option>)}</select></label>
            <label>Document reference<input required maxLength={300} value={ev.reference} onChange={e=>edit({reference:e.target.value})}/></label>
            <label>Document revision<input required maxLength={80} value={ev.revision} onChange={e=>edit({revision:e.target.value})}/></label>
            <label>Source date<input required type="date" value={ev.source_date} onChange={e=>edit({source_date:e.target.value})}/></label>
            <label>Declared document SHA-256<input pattern="[0-9a-f]{64}" maxLength={64} value={ev.document_sha256??""} onChange={e=>edit({document_sha256:e.target.value||null})}/></label>
            <button type="button" onClick={()=>update(i,{evidence:candidate.evidence.filter((_,k)=>k!==j)})}>Remove evidence</button>
          </div>
        })}
        <div className={styles.actions}><button type="button" disabled={candidate.evidence.length>=12} onClick={()=>update(i,{evidence:[...candidate.evidence,emptyEvidence()]})}>Add evidence reference</button><button type="button" onClick={()=>onChange({...value,candidates:value.candidates.filter((_,j)=>j!==i)})}>Remove candidate</button></div>
      </div>
    })}
    <button type="button" disabled={eligible.length===0||value.candidates.length>=28} onClick={()=>onChange({...value,candidates:[...value.candidates,newCandidate(eligible[0])]})}>Add OEM candidate</button>
  </details>
}
