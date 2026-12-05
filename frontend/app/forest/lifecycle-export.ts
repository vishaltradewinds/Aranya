/* Spreadsheet-safe projection of a server-revalidated lifecycle snapshot.
 * Free-form responsibility and document references remain in JSON, never CSV.
 * Dates are declared planning targets, not verified service schedules.
 */
const kinds=["COMMISSIONING","CALIBRATION","INSPECTION","PREVENTIVE_SERVICE","WARRANTY_REVIEW","REPLACEMENT_REVIEW"] as const
function record(value:unknown):Record<string,unknown>{
  if(!value||typeof value!=="object"||Array.isArray(value))throw new Error("Invalid lifecycle export record")
  return value as Record<string,unknown>
}
function digest(value:unknown):string{
  if(typeof value!=="string"||!/^[0-9a-f]{64}$/.test(value))throw new Error("Invalid lifecycle digest")
  return value
}
function date(value:unknown):string{
  if(typeof value!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(value))throw new Error("Invalid lifecycle date")
  const ms=Date.parse(value+"T00:00:00Z")
  if(!Number.isFinite(ms)||new Date(ms).toISOString().slice(0,10)!==value)throw new Error("Invalid lifecycle date")
  return value
}
function integer(value:unknown,min:number,max:number):number{
  if(typeof value!=="number"||!Number.isSafeInteger(value)||value<min||value>max)throw new Error("Invalid lifecycle integer")
  return value
}
export function lifecycleCsv(packet:unknown):string{
  const p=record(packet),l=record(p.lifecycle),q=record(p.qualification),engineering=record(p.engineering)
  if(p.simulated!==true||p.physical_activation_authorized!==false||p.procurement_authorized_inr!==0||
    l.contract!=="ARANYA-ASU-LIFECYCLE-PLAN/1"||l.status!=="HOLD_UNVERIFIED"||l.physical_assets_verified!==0||
    l.maintenance_completion_verified!==false||l.document_bytes_verified!==false||l.statutory_authorization_verified!==false||
    l.physical_activation_authorized!==false||l.procurement_authorized_inr!==0||
    l.qualification_sha256!==q.declaration_sha256||l.engineering_input_sha256!==engineering.input_sha256)throw new Error("Unexpected lifecycle authority or binding")
  const planning=date(record(l.declaration).planning_date)
  const candidates=l.candidate_plans
  if(!Array.isArray(candidates)||candidates.length<1||candidates.length>28)throw new Error("Invalid candidate coverage")
  const output=[
    "status,PLANNING_ONLY_NO_PHYSICAL_OR_PROCUREMENT_AUTHORIZATION",
    "dossier_sha256,"+digest(p.dossier_sha256),
    "lifecycle_sha256,"+digest(l.lifecycle_sha256),
    "qualification_sha256,"+digest(l.qualification_sha256),
    "planning_date,"+planning,
    "candidate_index,equipment_function,declared_quantity,candidate_sha256,task,target_date,days_from_planning_date,planning_status,evidence_sha256,completion_verified"
  ]
  candidates.forEach((value,index)=>{
    const c=record(value)
    if(integer(c.candidate_index,0,27)!==index||typeof c.function!=="string"||!/^EQ(?:0[1-9]|1[0-4])$/.test(c.function)||
      c.physical_asset_count!==null||c.installed_asset_identity_verified!==false||c.warranty_validity_verified!==false||
      !Array.isArray(c.tasks)||c.tasks.length!==kinds.length)throw new Error("Invalid candidate lifecycle coverage")
    const quantity=integer(c.declared_quantity,1,1000000),candidateDigest=digest(c.candidate_sha256)
    c.tasks.forEach((raw,i)=>{
      const t=record(raw)
      if(t.kind!==kinds[i]||t.completion_verified!==false)throw new Error("Invalid lifecycle task")
      const target=t.target_date===null?"UNKNOWN":date(t.target_date)
      const days=target==="UNKNOWN"?null:(Date.parse(target+"T00:00:00Z")-Date.parse(planning+"T00:00:00Z"))/86400000
      const status=days===null?"UNSCHEDULED":days<0?"PAST_TARGET":days===0?"TARGET_DATE":"FUTURE_TARGET"
      if(t.days_from_planning_date!==days||t.planning_status!==status)throw new Error("Lifecycle target mismatch")
      const evidence=t.evidence_sha256===null?"UNKNOWN":digest(t.evidence_sha256)
      output.push([index,c.function,quantity,candidateDigest,kinds[i],target,days===null?"UNKNOWN":days,status,evidence,"FALSE"].join(","))
    })
  })
  return output.join("\r\n")+"\r\n"
}
