import styles from "./workspace.module.css"

type Bounds = { xmin: number; ymin: number; xmax: number; ymax: number }
export type SpatialSnapshot = { unit_id: string; grid: string; bounds: Bounds; items: {id: string; label: string; x: number; y: number}[]; has_more: boolean; simulated: boolean; geographic_location_verified: boolean; physical_activation_authorized: boolean }

export function validSpatial(data: SpatialSnapshot, unit: string): boolean {
  if (!data || data.unit_id !== unit || data.grid !== "ARANYA-SYNTHETIC-LOCAL-GRID/1" || data.simulated !== true || data.geographic_location_verified !== false || data.physical_activation_authorized !== false || !data.bounds || !Array.isArray(data.items) || data.items.length > 100) return false
  const { xmin, ymin, xmax, ymax } = data.bounds
  if (![xmin,ymin,xmax,ymax].every(Number.isInteger) || !(0<=xmin && xmin<xmax && xmax<=1000000 && 0<=ymin && ymin<ymax && ymax<=1000000)) return false
  return data.items.every(p=>p && typeof p.id === "string" && typeof p.label === "string" && Number.isInteger(p.x) && Number.isInteger(p.y) && p.x>=xmin && p.x<=xmax && p.y>=ymin && p.y<=ymax)
}

export default function SpatialPanel({data}: {data: SpatialSnapshot | null}) {
  return <section className={styles.panel} aria-label="Synthetic spatial workspace">
    <h2>Jurisdiction and ASU layout</h2>
    <p>Local synthetic grid only. Not a geographic map, legal boundary, surveyed position or coverage estimate.</p>
    {data ? <>
      <svg viewBox="0 0 340 220" role="img" aria-label="Schematic of accessible ASU positions within the synthetic unit envelope" style={{width:"100%",maxWidth:680,height:"auto",display:"block"}}>
        <rect x="20" y="20" width="300" height="180" fill="#edf5ef" stroke="#527764" strokeDasharray="6 4"/>
        {data.items.map((p,i)=>{const b=data.bounds;const x=20+300*(p.x-b.xmin)/(b.xmax-b.xmin);const y=200-180*(p.y-b.ymin)/(b.ymax-b.ymin);return <g key={p.id}><circle cx={x} cy={y} r="10" fill="#195746"/><text x={x} y={y+3.5} fill="white" fontSize="9" textAnchor="middle">{i+1}</text></g>})}
      </svg>
      <p>{data.items.length}{data.has_more ? "+" : ""} accessible set positions. Axes are independently scaled local-grid values.</p>
      <ol>{data.items.map(p=><li key={p.id}>{p.label} ({p.id}) — x: {p.x}, y: {p.y}</li>)}</ol>
      {!data.items.length && <p>No accessible positions in the current snapshot. This does not establish absence of equipment.</p>}
    </> : <p>Spatial workspace unavailable or not granted. No location assumption.</p>}
  </section>
}
