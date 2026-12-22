import type {SpatialBoundsContract,SpatialWorkspaceContract} from "../../lib/aranya-contracts"
export type Bounds = SpatialBoundsContract
export type SpatialSnapshot = SpatialWorkspaceContract

export function validSpatial(data: SpatialSnapshot, unit: string): boolean {
  if (!data || data.unit_id !== unit || data.grid !== "ARANYA-SYNTHETIC-LOCAL-GRID/1" || data.simulated !== true || data.geographic_location_verified !== false || data.physical_activation_authorized !== false || !data.bounds || !Array.isArray(data.items) || data.items.length > 100) return false
  const { xmin, ymin, xmax, ymax } = data.bounds
  if (![xmin,ymin,xmax,ymax].every(Number.isInteger) || !(0<=xmin && xmin<xmax && xmax<=1000000 && 0<=ymin && ymin<ymax && ymax<=1000000)) return false
  return data.items.every(p=>p && typeof p.id === "string" && typeof p.label === "string" && Number.isInteger(p.x) && Number.isInteger(p.y) && p.x>=xmin && p.x<=xmax && p.y>=ymin && p.y<=ymax)
}
