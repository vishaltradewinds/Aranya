"use client"

import { useState } from "react"
import styles from "./workspace.module.css"
import {apiPaths} from "../../lib/aranya-api"
import type {DeviceRegisterRequest,DeviceDecisionRequest} from "../../lib/aranya-contracts"

type Device = { key_id: string; device: string; status: string; can_measure: boolean; can_approve: boolean; can_revoke: boolean; digest: string | null }
type SetRecord = { id: string; label: string; can_register: boolean; devices: Device[]; devices_has_more: boolean }
export type EquipmentWorkspace = { items: SetRecord[]; has_more: boolean; simulated: boolean; physical_activation_authorized: boolean }
type Measurement = { channel: string; unit: string; value: number; uncertainty: number; calibration_ref: string; quality: string }
type Frame = { sequence: number; observed_at: string; received_at: string | null; payload_sha256: string; measurements: Measurement[] }
type Diagnostic = { sequence: number; observed_at: string; received_at: string | null; payload_sha256: string; infrastructure_diagnostics: { profile: string; quality: string; supply_voltage_v: number | null; battery_charge_percent: number | null; solar_input_w: number | null; link_state: string; signal_strength_dbm: number | null; storage_free_percent: number | null; queue_pending: number | null; queue_blocked: number | null } }
type Page = { items: Frame[]; diagnostics?: Diagnostic[]; scanned: number; has_more: boolean; next_after: number | null; key_id: string; set_id: string; run: string; credential_active: boolean; simulated: boolean; physical_calibration_verified: boolean; physical_activation_authorized: boolean }
type Request = <T>(path: string, body?: object) => Promise<T>
type Selection = { set: string; device: Device }
const pathFor = (unit: string, set: string) => apiPaths.forest.deviceKeys(unit,set)

export default function EquipmentPanel({ workspace, unit, request, busy, action }: {workspace: EquipmentWorkspace | null; unit: string; request: Request; busy: boolean; action: (path: string, body: object, success: string) => Promise<void>}) {
  const [selected, setSelected] = useState<Selection | null>(null)
  const [run, setRun] = useState("")
  const [page, setPage] = useState<Page | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [registration, setRegistration] = useState<string | null>(null)
  const [key, setKey] = useState("")
  const [operator, setOperator] = useState("")
  const [device, setDevice] = useState<DeviceRegisterRequest["device"]>("camera-01")
  const [publicKey, setPublicKey] = useState("")
  const [confirmation, setConfirmation] = useState<{set: string; device: Device; verb: "approve-test" | "revoke-test"} | null>(null)
  const disabled = busy || loading
  async function load(after = 0) {
    if (!selected || !selected.device.can_measure || !/^[a-z0-9-]{1,20}$/.test(run)) return
    setLoading(true); setError(""); setPage(null)
    try {
      const query = new URLSearchParams({ run, after: String(after), limit: "20" })
      const result = await request<Page>(`${apiPaths.forest.deviceMeasurements(unit,selected.set,selected.device.key_id)}?${query}`)
      if (result.simulated !== true || result.physical_calibration_verified !== false || result.physical_activation_authorized !== false || result.key_id !== selected.device.key_id || result.set_id !== selected.set || result.run !== run) throw new Error("Unexpected measurement scope")
      setPage(result)
    } catch { setError("Measurements denied, unavailable or failed integrity checks. No zero-value assumption.") }
    finally { setLoading(false) }
  }
  return <section className={styles.panel} aria-label="Scoped equipment and measurements">
    <h2>ASU equipment and measurement workspace</h2>
    <p>Actions reflect server-reported permissions at refresh time. Every request is reauthorised. Synthetic equipment only.</p>
    {!workspace ? <p>Workspace unavailable or not granted.</p> : <>
      <p>{workspace.items.length}{workspace.has_more ? "+" : ""} accessible sets shown.</p>
      {workspace.items.map(s => <article className={styles.record} key={s.id}>
        <h3>{s.label} ({s.id})</h3>
        {s.can_register && <button disabled={disabled} onClick={() => {setRegistration(s.id);setConfirmation(null);setSelected(null);setPage(null)}}>Register inactive device</button>}
        {s.devices.map(d => <div key={d.key_id} data-equipment-key={d.key_id} className={styles.record}>
          <strong>{d.device} · {d.key_id}</strong><p>Credential: {d.status}</p>
          <div className={styles.actions}>
            {d.can_measure && <button disabled={disabled} onClick={() => {setSelected({set:s.id,device:d});setPage(null);setError("");setRegistration(null);setConfirmation(null)}}>View measurements</button>}
            {d.can_approve && d.digest && <button disabled={disabled} onClick={() => {setConfirmation({set:s.id,device:d,verb:"approve-test"});setSelected(null);setPage(null);setRegistration(null)}}>Review synthetic approval</button>}
            {d.can_revoke && d.digest && <button disabled={disabled} onClick={() => {setConfirmation({set:s.id,device:d,verb:"revoke-test"});setSelected(null);setPage(null);setRegistration(null)}}>Review revocation</button>}
          </div>
        </div>)}
        {!s.devices.length && <p>No registered device records in this accessible set.</p>}
        {s.devices_has_more && <p>Device list truncated.</p>}
      </article>)}
      {registration && <form className={styles.record} onSubmit={e => {e.preventDefault();void action(pathFor(unit,registration),{key_id:key,operator,device,public_key_hex:publicKey} satisfies DeviceRegisterRequest,"Inactive device registration recorded")}}>
        <h3>Register inactive device — {registration}</h3>
        <label>Key identifier<input required pattern="[a-z0-9-]{1,36}" maxLength={36} value={key} onChange={e=>setKey(e.target.value)} disabled={disabled}/></label>
        <label>Operator identifier<input required maxLength={40} value={operator} onChange={e=>setOperator(e.target.value)} disabled={disabled}/></label>
        <label>Device role<select value={device} onChange={e=>setDevice(e.target.value as DeviceRegisterRequest["device"])} disabled={disabled}><option value="camera-01">Camera</option><option value="gas-01">Environmental</option><option value="weather-01">Weather</option></select></label>
        <label>Ed25519 public key (64 lowercase hexadecimal characters)<input required pattern="[0-9a-f]{64}" maxLength={64} value={publicKey} onChange={e=>setPublicKey(e.target.value)} disabled={disabled}/></label>
        <p>Never enter a private key. Registration does not authorise operation.</p>
        <div className={styles.actions}><button disabled={disabled}>Register</button><button type="button" disabled={disabled} onClick={()=>setRegistration(null)}>Cancel</button></div>
      </form>}
      {confirmation && <div className={styles.record}>
        <h3>{confirmation.verb === "approve-test" ? "Confirm synthetic approval" : "Confirm terminal revocation"}</h3>
        <p>{confirmation.set} · {confirmation.device.key_id}</p><p>Binding digest: <code>{confirmation.device.digest}</code></p>
        <p>{confirmation.verb === "approve-test" ? "Authorises synthetic telemetry only, not field deployment." : "Revocation stops new telemetry and replay; historical evidence remains."}</p>
        <div className={styles.actions}><button disabled={disabled} onClick={()=>void action(apiPaths.forest.deviceKeyAction(unit,confirmation.set,confirmation.device.key_id,confirmation.verb),{digest:confirmation.device.digest} satisfies DeviceDecisionRequest,"Synthetic device decision recorded")}>Confirm {confirmation.verb === "approve-test" ? "approval" : "revocation"}</button><button disabled={disabled} onClick={()=>setConfirmation(null)}>Cancel</button></div>
      </div>}
      {selected && <div className={styles.record}>
        <h3>Historical measurements — {selected.device.key_id}</h3>
        <form onSubmit={e=>{e.preventDefault();void load()}}><label>Telemetry run identifier<input required pattern="[a-z0-9-]{1,20}" maxLength={20} value={run} onChange={e=>{setRun(e.target.value);setPage(null);setError("")}} disabled={disabled}/></label><button disabled={disabled}>Load verified page</button></form>
        <p>Calibration references and uncertainty are synthetic claims; no physical calibration is verified.</p>
        <div aria-live="polite">{loading && <p>Loading measurement evidence…</p>}{error && <p>{error}</p>}</div>
        {page && <><p>{page.items.length} numeric frames in {page.scanned} scanned receipts. Credential: {page.credential_active ? "active" : "inactive"}.</p>
          {page.items.map(f=><article className={styles.record} key={f.sequence}><strong>Sequence {f.sequence} · {f.observed_at}</strong><p>Received: {f.received_at ?? "Unknown"} · Digest: <code>{f.payload_sha256}</code></p>{f.measurements.map(m=><p key={m.channel}><strong>{m.channel.replaceAll("_"," ")}</strong>: {m.value} ± {m.uncertainty} {m.unit} · {m.quality} · {m.calibration_ref}</p>)}</article>)}
          {!page.items.length && <p>No numeric frames in this page. This is not a zero reading.</p>}
          {!!page.diagnostics?.length && <><h3>Synthetic infrastructure diagnostics</h3><p>Historical fixture readings, not live physical equipment status.</p>{page.diagnostics.map(f=><article className={styles.record} key={f.sequence}><strong>Sequence {f.sequence} · {f.observed_at}</strong><p>{f.infrastructure_diagnostics.profile} · {f.infrastructure_diagnostics.quality}</p><p>Supply: {f.infrastructure_diagnostics.supply_voltage_v ?? "Unknown"} V · Battery: {f.infrastructure_diagnostics.battery_charge_percent ?? "Unknown"} % · Solar input: {f.infrastructure_diagnostics.solar_input_w ?? "Unknown"} W</p><p>Link: {f.infrastructure_diagnostics.link_state} · Signal: {f.infrastructure_diagnostics.signal_strength_dbm ?? "Unknown"} dBm</p><p>Storage free: {f.infrastructure_diagnostics.storage_free_percent ?? "Unknown"} % · Queue pending: {f.infrastructure_diagnostics.queue_pending ?? "Unknown"} · Blocked: {f.infrastructure_diagnostics.queue_blocked ?? "Unknown"}</p><p>Received: {f.received_at ?? "Unknown"} · Digest: <code>{f.payload_sha256}</code></p></article>)}</>}
          {page.has_more && page.next_after !== null && <button disabled={disabled} onClick={()=>void load(page.next_after!)}>Next page</button>}
        </>}
      </div>}
    </>}
  </section>
}
