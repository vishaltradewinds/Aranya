"use client"
import {useState} from "react"
import styles from "./workspace.module.css"
import {apiPaths} from "../../lib/aranya-api"
import type {GatewayRegisterRequest,GatewayDecisionRequest} from "../../lib/aranya-contracts"

type Receipt={run:string;sequence:number;received_at:string;payload_sha256:string;capture_sha256:string}
type Gateway={key_id:string;gateway_id:string;operator_id:string;status:string;can_approve:boolean;can_revoke:boolean;binding_sha256:string|null;latest_verified_receipt:Receipt|null;reception_status:string;physical_connectivity:null;edge_queue_depth:null;physical_health_verified:boolean}
type SetRow={id:string;label:string;can_register:boolean;keys:Gateway[];keys_has_more:boolean}
export type GatewayWorkspace={unit_id:string;items:SetRow[];has_more:boolean;as_of:string;simulated:boolean;physical_activation_authorized:boolean;physical_health_verified:boolean}
export function validGateway(data:GatewayWorkspace,unit:string){
  return data?.unit_id===unit&&data.simulated===true&&data.physical_activation_authorized===false&&data.physical_health_verified===false&&Array.isArray(data.items)&&data.items.every(s=>Array.isArray(s.keys)&&s.keys.every(k=>k.physical_health_verified===false&&k.physical_connectivity===null&&k.edge_queue_depth===null))
}
type Confirm={set:string;key:Gateway;verb:"approve-test"|"revoke-test"}
export default function GatewayPanel({data,unit,busy,action}:{data:GatewayWorkspace|null;unit:string;busy:boolean;action:(path:string,body:object,success:string)=>Promise<void>}){
  const [register,setRegister]=useState<string|null>(null)
  const [confirm,setConfirm]=useState<Confirm|null>(null)
  const [key,setKey]=useState("")
  const [gateway,setGateway]=useState("")
  const [operator,setOperator]=useState("")
  const [pub,setPub]=useState("")
  const path=(set:string)=>apiPaths.forest.gatewayKeys(unit,set)
  return <section className={styles.panel} data-gateway-workspace="true" aria-label="Industrial gateway management">
    <h2>Industrial gateway management</h2>
    <p>Test credentials and verified historical diagnostic receipts only. Physical connectivity, power and local pending queue: unknown. No physical activation.</p>
    {!data?<p>Gateway workspace unavailable or not granted.</p>:<>
      <p>Snapshot: {data.as_of} · {data.items.length}{data.has_more?"+":""} granted sets</p>
      {!data.items.length&&<p>No visible gateway grants. This does not establish absence of gateways.</p>}
      {data.items.map(s=><article className={styles.record} key={s.id}>
        <h3>{s.label} ({s.id})</h3>
        {s.can_register===true&&<button disabled={busy} onClick={()=>{setRegister(s.id);setConfirm(null);setKey("");setGateway("");setOperator("");setPub("")}}>Register inactive gateway</button>}
        {s.keys.map(k=><div className={styles.record} key={k.key_id}>
          <strong>{k.gateway_id} · {k.key_id}</strong><p>Operator: {k.operator_id} · Credential: {k.status}</p>
          <p>Receipt activity: {k.reception_status.replaceAll("_"," ")}</p>
          {k.latest_verified_receipt?<p>Historical verified receipt: {k.latest_verified_receipt.run} / {k.latest_verified_receipt.sequence} · {k.latest_verified_receipt.received_at} · <code>{k.latest_verified_receipt.payload_sha256}</code></p>:<p>No visible diagnostic receipt.</p>}
          <div className={styles.actions}>
            {k.can_approve===true&&k.binding_sha256&&<button disabled={busy} onClick={()=>{setConfirm({set:s.id,key:k,verb:"approve-test"});setRegister(null)}}>Approve gateway test credential</button>}
            {k.can_revoke===true&&k.binding_sha256&&<button disabled={busy} onClick={()=>{setConfirm({set:s.id,key:k,verb:"revoke-test"});setRegister(null)}}>Revoke gateway test credential</button>}
          </div>
        </div>)}
        {s.keys_has_more&&<p>Partial key inventory; additional keys not shown.</p>}
      </article>)}
      {register&&<form onSubmit={e=>{e.preventDefault();void action(path(register),{key_id:key,gateway_id:gateway,operator_id:operator,public_key_hex:pub} satisfies GatewayRegisterRequest,"Inactive synthetic gateway registered")}}>
        <h3>Register gateway in {register}</h3>
        <label>Gateway key ID<input required pattern="[a-z0-9-]{1,36}" value={key} onChange={e=>setKey(e.target.value)} disabled={busy}/></label>
        <label>Gateway identifier<input required pattern="[A-Za-z0-9_-]{1,40}" value={gateway} onChange={e=>setGateway(e.target.value)} disabled={busy}/></label>
        <label>Gateway operator ID<input required pattern="[A-Za-z0-9_-]{1,40}" value={operator} onChange={e=>setOperator(e.target.value)} disabled={busy}/></label>
        <label>Gateway Ed25519 public key (hex)<input required pattern="[0-9a-f]{64}" value={pub} onChange={e=>setPub(e.target.value)} disabled={busy}/></label>
        <p>Public key only. Never enter a private key.</p><button disabled={busy}>Register test gateway</button><button type="button" disabled={busy} onClick={()=>setRegister(null)}>Cancel gateway registration</button>
      </form>}
      {confirm&&<div className={styles.record}><p>Confirm {confirm.verb==="approve-test"?"independent test approval":"terminal test revocation"} for {confirm.key.key_id} in {confirm.set}. No operational authority.</p><button disabled={busy} onClick={()=>void action(apiPaths.forest.gatewayKeyAction(unit,confirm.set,confirm.key.key_id,confirm.verb),{binding_sha256:confirm.key.binding_sha256} satisfies GatewayDecisionRequest,"Gateway test credential decision recorded")}>Confirm gateway decision</button><button disabled={busy} onClick={()=>setConfirm(null)}>Cancel gateway decision</button></div>}
    </>}
  </section>
}
