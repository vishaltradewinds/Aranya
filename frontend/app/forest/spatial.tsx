import styles from "./workspace.module.css"

import type { SpatialSnapshot } from "./spatial-validation"
export type { SpatialSnapshot } from "./spatial-validation"
export { validSpatial } from "./spatial-validation"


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
