"use client"
import styles from "./workspace.module.css"
import type {EquipmentWorkspace} from "./equipment"
import type {GatewayWorkspace} from "./gateway"
import type {SpatialSnapshot} from "./spatial"

type Reception={items:{set_id:string;key_id:string;status:string}[];has_more:boolean;as_of:string;simulated:boolean;physical_health_verified:boolean}
type Dossiers={items:{payload:unknown;review_requested?:boolean}[];has_more:boolean;simulated:boolean}
type Props={unit:string;equipment:Reception|null;inventory:EquipmentWorkspace|null;gateways:GatewayWorkspace|null;spatial:SpatialSnapshot|null;dossiers:Dossiers|null;mode:"field"|"review"|"equipment";busy:boolean}

function sourceState(count:number,partial:boolean){
  return count===0?"No visible records":count+(partial?"+":"")+" visible records"
}

export default function ReadinessPanel({unit,equipment,inventory,gateways,spatial,dossiers,mode,busy}:Props){
  // Only join already authorized snapshots on their canonical set IDs.
  // A missing row is never equivalent to zero installed equipment or a
  // healthy site; independently granted sources may cover different sets.
  const sets=new Set<string>()
  equipment?.items.forEach(d=>sets.add(d.set_id))
  inventory?.items.forEach(s=>sets.add(s.id))
  gateways?.items.forEach(s=>sets.add(s.id))
  spatial?.items.forEach(s=>sets.add(s.id))
  const ordered=[...sets].sort()
  const shown=ordered.slice(0,20)
  const partial=ordered.length>20||!!equipment?.has_more||!!inventory?.has_more||!!gateways?.has_more||!!spatial?.has_more||
    !!inventory?.items.some(s=>s.devices_has_more)||!!gateways?.items.some(s=>s.keys_has_more)
  return <section className={styles.panel} data-readiness-workspace="true" aria-label="ASU operational readiness overview">
    <h2>ASU operational readiness overview</h2>
    <p>Beat: {unit} · Visible evidence only · Synthetic laboratory</p>
    <p data-readiness-hold="true"><strong>Physical and statutory readiness: HOLD — not verified.</strong></p>
    <p>Separate permissions and retrieval times apply to each source. These are not an atomic or complete inventory, a legal authorization, or a readiness score.</p>
    {busy?<p>Refreshing authorised evidence…</p>:<>
      <div className={styles.readinessSources}>
        <article className={styles.record}><h3>Sensor reception</h3><p>{equipment?sourceState(equipment.items.length,equipment.has_more):"Unavailable or not granted"}</p>{equipment&&<p>Snapshot: {equipment.as_of}</p>}</article>
        <article className={styles.record}><h3>Equipment credentials</h3><p>{inventory?sourceState(inventory.items.length,inventory.has_more)+" (sets)":"Unavailable or not granted"}</p></article>
        <article className={styles.record}><h3>Gateway evidence</h3><p>{gateways?sourceState(gateways.items.length,gateways.has_more)+" (sets)":"Unavailable or not granted"}</p>{gateways&&<p>Snapshot: {gateways.as_of}</p>}</article>
        <article className={styles.record}><h3>Synthetic spatial scope</h3><p>{spatial?sourceState(spatial.items.length,spatial.has_more)+" (positions)":"Unavailable or not granted"}</p></article>
      </div>
      {partial&&<p data-readiness-partial="true">Partial results. Additional authorised records may not be shown.</p>}
      {!shown.length&&<p>No ASU records visible in these snapshots. Installed inventory is unknown.</p>}
      {shown.map(id=>{
        const sensor=equipment?.items.filter(d=>d.set_id===id)
        const devices=inventory?.items.find(s=>s.id===id)
        const gateway=gateways?.items.find(s=>s.id===id)
        const position=spatial?.items.find(s=>s.id===id)
        const recent=sensor?.filter(d=>d.status==="RECENT_RECEIPT").length
        const gatewayRecent=gateway?.keys.filter(k=>k.reception_status==="RECENT_RECEIPT").length
        return <article className={styles.record} key={id} data-readiness-set={id}>
          <h3>ASU {id}</h3>
          <p>Sensor reception: {sensor?.length?recent+" recent / "+sensor.length+" visible credentials":"No visible reception records; unknown"}.</p>
          <p>Equipment registry: {devices?devices.devices.length+(devices.devices_has_more?"+":"")+" visible credentials":"No visible registry set; unknown"}.</p>
          <p>Gateway registry: {gateway?gateway.keys.length+(gateway.keys_has_more?"+":"")+" visible credentials; "+gatewayRecent+" recent receipt(s)":"No visible gateway set; unknown"}.</p>
          <p>Historical gateway evidence: {gateway?gateway.keys.filter(k=>k.latest_verified_receipt!==null).length+" visible keys with a verified latest receipt":"Unknown"}.</p>
          <p>Spatial evidence: {position?"Synthetic local-grid position only":"No visible position; unknown"}.</p>
          <p>Live connectivity, battery, local pending evidence, physical maintenance condition and installed inventory: unknown.</p>
        </article>
      })}
      <article className={styles.record} data-readiness-dossiers="true"><h3>Beat-level deployment dossiers</h3>
        <p>{mode==="equipment"?"Not requested in equipment mode":dossiers?sourceState(dossiers.items.length,dossiers.has_more):"Unavailable or not granted"}.</p>
        <p>Drafts and review records are not assigned to individual ASUs by this overview. They do not establish equipment qualification, procurement sanction or statutory authorization.</p>
      </article>
    </>}
    <p>Next physical acceptance requirements: authorised site survey, OEM hardware and firmware qualification, measured power and communication performance, maintenance plan, independent security and field acceptance, and applicable statutory approvals.</p>
  </section>
}
