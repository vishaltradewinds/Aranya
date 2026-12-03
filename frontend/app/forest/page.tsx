"use client"

import { useState } from "react"
import styles from "./workspace.module.css"

type Mode = "field" | "review"
type Context = { id: string; name: string; kind: string }
type Dossier = { id: string; digest: string; payload: unknown; review_requested?: boolean }
type Observation = { id: string; kind: string; observed_at: string; note: string; payload_sha256: string }
type Session = { token: string; unit: string; mode: Mode }
type Queue<T> = { items: T[]; has_more: boolean; simulated: boolean }
const api = process.env.NEXT_PUBLIC_ARANYA_API_URL || "http://localhost:8000"

async function call<T>(session: Session, path: string, body?: object): Promise<T> {
  const url = new URL(api)
  if (!(["localhost", "127.0.0.1", "[::1]"].includes(url.hostname) || url.protocol === "https:")) {
    throw new Error("Lab API must use HTTPS or loopback")
  }
  const response = await fetch(`${api.replace(/\/$/, "")}${path}`, {
    method: body ? "POST" : "GET",
    headers: { Authorization: `Bearer ${session.token}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store", redirect: "error", credentials: "omit",
  })
  if (!response.ok) throw new Error(`Request denied or unavailable (HTTP ${response.status})`)
  return response.json() as Promise<T>
}
function dossierDetails(payload: unknown): string {
  try {
    const value = typeof payload === "string" ? JSON.parse(payload) : payload
    return `${value.virtual_site ?? "Virtual site"} · ${value.virtual_sets ?? "Unknown"} sets · ${value.purpose ?? "Purpose unavailable"}`
  } catch { return "Dossier details unavailable" }
}

export default function ForestWorkspace() {
  const [token, setToken] = useState("")
  const [unit, setUnit] = useState("")
  const [mode, setMode] = useState<Mode>("field")
  const [session, setSession] = useState<Session | null>(null)
  const [context, setContext] = useState<Context | null>(null)
  const [dossiers, setDossiers] = useState<Queue<Dossier> | null>(null)
  const [observations, setObservations] = useState<Queue<Observation> | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  const [key, setKey] = useState("")
  const [site, setSite] = useState("VIRTUAL-DEMO")
  const [purpose, setPurpose] = useState("Synthetic wildfire bench")
  const [sets, setSets] = useState("1")
  const [reason, setReason] = useState("")
  const forestPath = (s: Session) => `/api/v1/forest/units/${encodeURIComponent(s.unit)}`
  const wildPath = (s: Session) => `/api/v1/wildfire/units/${encodeURIComponent(s.unit)}`

  async function refresh(s: Session) {
    setDossiers(null); setObservations(null); setErrors([])
    const jobs = [call<Queue<Dossier>>(s, forestPath(s) + (s.mode === "field" ? "/dossiers" : "/dossier-review"))]
    const results = await Promise.allSettled(jobs)
    const dossierResult = results[0]
    if (dossierResult.status === "fulfilled" && dossierResult.value.simulated === true) setDossiers(dossierResult.value)
    else setErrors(e => [...e, "Dossier workspace unavailable or not granted."])
    if (s.mode === "review") {
      try {
        const queue = await call<Queue<Observation>>(s, wildPath(s) + "/review-queue")
        if (queue.simulated !== true) throw new Error("Not simulated")
        setObservations(queue)
      } catch { setErrors(e => [...e, "Wildfire review workspace unavailable or not granted."]) }
    }
  }
  async function connect() {
    setBusy(true); setNotice(""); setErrors([]); setContext(null); setSession(null)
    const s: Session = { token: token.trim(), unit: unit.trim(), mode }
    try {
      const c = await call<Context>(s, forestPath(s) + "/context")
      setContext(c); setSession(s); setToken(""); await refresh(s)
    } catch (e) { setErrors([e instanceof Error ? e.message : "Connection failed"]) }
    finally { setBusy(false) }
  }
  async function action(path: string, body: object, success: string) {
    if (!session || busy) return
    setBusy(true); setNotice(""); setErrors([])
    try { await call(session, path, body); setNotice(success); await refresh(session) }
    catch (e) { setErrors([e instanceof Error ? e.message : "Request failed"]) }
    finally { setBusy(false) }
  }
  function disconnect() {
    setSession(null); setContext(null); setDossiers(null); setObservations(null); setToken(""); setReason(""); setErrors([]); setNotice("")
  }
  return <main className={styles.shell}>
    <header className={styles.header}><p className={styles.eyebrow}>ARANYA / FOREST DEPARTMENT</p><h1>Virtual Operations Centre</h1><p>ASU-01 lab · Synthetic evidence only · Physical activation not authorised</p></header>
    {!session ? <form className={styles.panel} onSubmit={e => { e.preventDefault(); void connect() }}>
      <h2>Connect to authorised lab workspace</h2>
      <label>Unit identifier<input required maxLength={40} value={unit} onChange={e => setUnit(e.target.value)} disabled={busy}/></label>
      <label>Lab access token<input required type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} disabled={busy}/></label>
      <label>Workspace<select value={mode} onChange={e => setMode(e.target.value as Mode)} disabled={busy}><option value="field">Beat / field staff</option><option value="review">Independent reviewer</option></select></label>
      <p>Use an existing scoped test identity. No token is stored in browser storage. Access is checked by the API.</p>
      <button disabled={busy || !token.trim() || !unit.trim()}>{busy ? "Connecting…" : "Connect"}</button>
    </form> : <>
      <section className={styles.panel}><h2>{context?.name}</h2><p>{context?.kind} · {context?.id} · {session.mode === "field" ? "Field operations" : "Independent review"}</p><div className={styles.actions}><button disabled={busy} onClick={async () => { setBusy(true); try { await refresh(session) } finally { setBusy(false) } }}>Refresh workspace</button><button disabled={busy} onClick={disconnect}>Disconnect</button></div></section>
      <div className={styles.grid}>
      <section className={styles.panel}>
        <h2>{session.mode === "field" ? "Deployment dossiers" : "Deployment review queue"}</h2>
        {session.mode === "field" && dossiers && <form onSubmit={e => { e.preventDefault(); void action(forestPath(session)+"/dossiers",{request_key:key,virtual_site:site,purpose,virtual_sets:Number(sets)},"Virtual dossier saved") }}>
          <label>Unique request reference<input required maxLength={80} value={key} onChange={e=>setKey(e.target.value)} disabled={busy}/></label>
          <label>Virtual site<input required pattern="VIRTUAL-[A-Za-z0-9_-]+" maxLength={100} value={site} onChange={e=>setSite(e.target.value)} disabled={busy}/></label>
          <label>Purpose<textarea required maxLength={500} value={purpose} onChange={e=>setPurpose(e.target.value)} disabled={busy}/></label>
          <label>Virtual set count<input required type="number" min={0} max={100} step={1} value={sets} onChange={e=>setSets(e.target.value)} disabled={busy}/></label>
          <button disabled={busy}>Create virtual dossier</button>
        </form>}
        {dossiers ? <><p>{dossiers.items.length}{dossiers.has_more ? "+" : ""} records shown</p>{dossiers.items.map(d => <article className={styles.record} key={d.id}><strong>{dossierDetails(d.payload)}</strong><p>Digest: <code>{d.digest.slice(0,12)}…</code></p>{session.mode === "field" ? <button disabled={busy || d.review_requested} onClick={()=>void action(forestPath(session)+`/dossiers/${encodeURIComponent(d.id)}/request-review`,{digest:d.digest},"Review requested; dossier remains draft")}>{d.review_requested ? "Review requested" : "Request review"}</button> : <div className={styles.actions}>{(["READY_FOR_SYNTHETIC_ASSESSMENT","RETURN_FOR_CORRECTION"] as const).map(decision=><button key={decision} disabled={busy || !reason.trim()} onClick={()=>void action(forestPath(session)+`/dossier-review/${encodeURIComponent(d.id)}`,{digest:d.digest,decision,reason},"Synthetic review recorded")}>{decision === "READY_FOR_SYNTHETIC_ASSESSMENT" ? "Ready for assessment" : "Return for correction"}</button>)}</div>}</article>)}</> : <p>Queue unavailable. No zero-count assumption.</p>}
      </section>
      <section className={styles.panel}><h2>{session.mode === "review" ? "Wildfire observation review" : "Virtual field-set integration"}</h2>
        {session.mode === "review" ? <><label>Reason for next review decision<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)} disabled={busy}/></label><p>Decisions apply only to injected synthetic signals.</p>{observations ? <><p>{observations.items.length}{observations.has_more ? "+" : ""} pending records shown</p>{observations.items.map(o=><article className={styles.record} key={o.id}><strong>{o.kind} — simulated</strong><p>{o.note}</p><p>{o.observed_at}</p><div className={styles.actions}>{(["SIMULATED_FIRE_SUPPORTED","DISMISSED"] as const).map(decision=><button key={decision} disabled={busy || !reason.trim()} onClick={()=>void action(wildPath(session)+`/observations/${encodeURIComponent(o.id)}/review`,{source_digest:o.payload_sha256,decision,reason},"Observation review recorded; no operational incident")}>{decision === "DISMISSED" ? "Dismiss" : "Support synthetic signal"}</button>)}</div></article>)}</> : <p>Queue unavailable. No zero-count assumption.</p>}</> : <><p>Camera, environmental sensor and weather fixtures send signed frames through the local ASU virtual edge client.</p><p>Device credentials are provisioned outside the browser. This workspace does not claim live device health or generate sensor data.</p><code>python -m app.virtual_edge --help</code></>}
      </section></div>
    </>}
    <div aria-live="polite" className={styles.messages}>{busy && <p>Processing request…</p>}{notice && <p>{notice}</p>}{errors.map((e,i)=><p key={i}>{e}</p>)}</div>
  </main>
}
