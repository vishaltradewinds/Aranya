export type Bounds = { xmin: number; ymin: number; xmax: number; ymax: number }
export type SpatialSnapshot = { unit_id: string; grid: string; bounds: Bounds; items: {id: string; label: string; x: number; y: number}[]; has_more: boolean; simulated: boolean; geographic_location_verified: boolean; physical_activation_authorized: boolean }
