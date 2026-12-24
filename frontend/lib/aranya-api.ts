export type FeatureCapability = {
  available: boolean
  mode: "managed" | "simulation" | "advisory" | "unavailable"
  reason: string
}
export type RuntimeCapability = {
  environment: string
  application_domain: string
  simulation: boolean
  release_state: "HOLD"
}
export type DomainCapabilities = {
  forest: boolean
  economy: boolean
}
export type FeatureCapabilities = {
  forest_context: FeatureCapability
  forest_observations: FeatureCapability
  forest_advanced_workspaces: FeatureCapability
  economy_workflows: FeatureCapability
  forest_identity_administration: FeatureCapability
  economy_identity_administration: FeatureCapability
  credential_challenge_exchange: FeatureCapability
  reviewer_grant_administration: FeatureCapability
}
export type AranyaCapabilities = {
  contract: "ARANYA-CAPABILITIES/1"
  api_version: string
  runtime: RuntimeCapability
  domains: DomainCapabilities
  features: FeatureCapabilities
  authorization_notice: string
}
export class ApiError extends Error {
  constructor(readonly status: number, message = "Request denied or unavailable") {
    super(message)
    this.name = "ApiError"
  }
}
const configuredApi = process.env.NEXT_PUBLIC_ARANYA_API_URL || "http://localhost:8000"
export function apiOrigin(): string {
  const url = new URL(configuredApi)
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
  if (!(url.protocol === "https:" || (loopback && url.protocol === "http:")) ||
      url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("ARANYA API must use HTTPS or loopback")
  }
  return url.origin
}
type ApiRequestOptions = {
  token?: string
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  body?: object | FormData
  signal?: AbortSignal
  timeoutMs?: number
}
const DEFAULT_REQUEST_TIMEOUT_MS = 20_000
const MAX_REQUEST_TIMEOUT_MS = 120_000

function requestTimeout(options: ApiRequestOptions): number {
  const timeout = options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS
  if (!Number.isInteger(timeout) || timeout < 1 || timeout > MAX_REQUEST_TIMEOUT_MS) {
    throw new Error(`ARANYA API timeoutMs must be an integer between 1 and ${MAX_REQUEST_TIMEOUT_MS}`)
  }
  return timeout
}

async function withRequestDeadline<T>(
  operation: (signal: AbortSignal) => Promise<T>,
  callerSignal: AbortSignal | undefined,
  timeoutMs: number,
): Promise<T> {
  const controller = new AbortController()
  const abortFromCaller = () => controller.abort(callerSignal?.reason)
  if (callerSignal?.aborted) abortFromCaller()
  else callerSignal?.addEventListener("abort", abortFromCaller, { once: true })
  const timer = setTimeout(
    () => controller.abort(new DOMException("ARANYA API request deadline exceeded", "TimeoutError")),
    timeoutMs,
  )
  try {
    return await operation(controller.signal)
  } finally {
    clearTimeout(timer)
    callerSignal?.removeEventListener("abort", abortFromCaller)
  }
}

function requestInit(path: string, options: ApiRequestOptions, signal: AbortSignal): RequestInit {
  if (!path.startsWith("/") || path.startsWith("//")) throw new Error("Invalid API path")
  const multipart = typeof FormData !== "undefined" && options.body instanceof FormData
  const body: BodyInit | undefined = options.body === undefined
    ? undefined
    : multipart ? options.body as FormData : JSON.stringify(options.body)
  return {
    method: options.method ?? (options.body ? "POST" : "GET"),
    headers: {
      ...(options.token ? { Authorization: "Bearer " + options.token } : {}),
      ...(options.body && !multipart ? { "Content-Type": "application/json" } : {}),
    },
    body,
    signal,
    cache: "no-store",
    redirect: "error",
    credentials: "omit",
  }
}

export async function apiFetch(path: string, options: ApiRequestOptions = {}): Promise<Response> {
  const timeoutMs = requestTimeout(options)
  return withRequestDeadline(async signal => {
    const response = await fetch(apiOrigin() + path, requestInit(path, options, signal))
    if (!response.ok) throw new ApiError(response.status)
    return response
  }, options.signal, timeoutMs)
}
export async function apiJson<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const timeoutMs = requestTimeout(options)
  return withRequestDeadline(async signal => {
    const response = await fetch(apiOrigin() + path, requestInit(path, options, signal))
    if (!response.ok) throw new ApiError(response.status)
    return await response.json() as T
  }, options.signal, timeoutMs)
}
export async function getCapabilities(signal?: AbortSignal): Promise<AranyaCapabilities> {
  const value = await apiJson<AranyaCapabilities>("/api/v1/platform/capabilities", { signal })
  if (!value || value.contract !== "ARANYA-CAPABILITIES/1" ||
      !["development", "test", "staging", "production"].includes(value.runtime?.environment) ||
      !["forest", "economy", "combined_lab"].includes(value.runtime?.application_domain) ||
      typeof value.runtime?.simulation !== "boolean" || value.runtime?.release_state !== "HOLD" ||
      typeof value.domains?.forest !== "boolean" || typeof value.domains?.economy !== "boolean" ||
      typeof value.authorization_notice !== "string" || !value.authorization_notice ||
      !value.features || Object.values(value.features).length !== 8 || Object.values(value.features).some(feature =>
        !feature || typeof feature.available !== "boolean" ||
        !["managed", "simulation", "advisory", "unavailable"].includes(feature.mode) ||
        typeof feature.reason !== "string" || !feature.reason)) {
    throw new Error("Unsupported ARANYA capability contract")
  }
  return value
}
export function unavailableReason(capability: FeatureCapability | undefined): string {
  return capability?.reason || "The backend has not advertised this capability."
}

const segment = (value: string) => encodeURIComponent(value)
export const apiPaths = {
  capabilities: "/api/v1/platform/capabilities",
  forest: {
    unit: (unit: string) => "/api/v1/forest/units/" + segment(unit),
    context: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/context",
    deviceHealth: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/device-health",
    equipmentWorkspace: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/equipment-workspace",
    spatialWorkspace: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/spatial-workspace",
    gatewayWorkspace: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/gateway-workspace",
    dossiers: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/dossiers",
    dossierReview: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/dossier-review",
    siteDesign: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/site-design",
    siteDesignPreparedness: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/site-design/preparedness",
    siteDesignEcology: (unit: string) => "/api/v1/forest/units/" + segment(unit) + "/site-design/ecology",
    dossierExport: (unit: string, area: "dossiers" | "dossier-review", id: string) => "/api/v1/forest/units/" + segment(unit) + "/" + area + "/" + segment(id) + "/engineering-export",
    dossierRequestReview: (unit: string, id: string) => "/api/v1/forest/units/" + segment(unit) + "/dossiers/" + segment(id) + "/request-review",
    dossierReviewDecision: (unit: string, id: string) => "/api/v1/forest/units/" + segment(unit) + "/dossier-review/" + segment(id),
    deviceKeys: (unit: string, set: string) => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/devices",
    deviceMeasurements: (unit: string, set: string, key: string) => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/devices/" + segment(key) + "/measurements",
    deviceKeyAction: (unit: string, set: string, key: string, action: "approve-test" | "revoke-test") => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/devices/" + segment(key) + "/" + action,
    gatewayKeys: (unit: string, set: string) => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/gateway-keys",
    gatewayKeyAction: (unit: string, set: string, key: string, action: "approve-test" | "revoke-test") => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/gateway-keys/" + segment(key) + "/" + action,
    asuSpatialAssessment: (unit: string, set: string) => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/spatial-assessment",
    asuSpatialTaskHistory: (unit: string, set: string) => "/api/v1/forest/units/" + segment(unit) + "/asu-sets/" + segment(set) + "/spatial-assessment/task-history",
    wildfireUnit: (unit: string) => "/api/v1/wildfire/units/" + segment(unit),
    wildfireIncidentLifecycle: (unit: string) => "/api/v1/wildfire/units/" + segment(unit) + "/incident-lifecycle",
    wildfireObservations: (unit: string) => "/api/v1/wildfire/units/" + segment(unit) + "/observations",
    wildfireReviewQueue: (unit: string) => "/api/v1/wildfire/units/" + segment(unit) + "/review-queue",
    wildfireReviewedCandidates: (unit: string) => "/api/v1/wildfire/units/" + segment(unit) + "/reviewed-candidates",
    wildfireObservationReview: (unit: string, observation: string) => "/api/v1/wildfire/units/" + segment(unit) + "/observations/" + segment(observation) + "/review",
    wildfireLifecycleAction: (unit: string, observation: string, action: string) => "/api/v1/wildfire/units/" + segment(unit) + "/" + (action === "open-synthetic-incident" ? "observations/" : "incidents/") + segment(observation) + "/" + action,
  },
  economy: {
    aiSession: "/api/v1/ai/session",
    aiUnderstand: "/api/v1/ai/understand",
    journeys: "/api/v1/journeys",
    journey: (id: string) => "/api/v1/journeys/" + segment(id),
    journeyAdvance: (id: string) => "/api/v1/journeys/" + segment(id) + "/advance",
    tasks: "/api/v1/work/tasks",
    task: (id: string) => "/api/v1/work/tasks/" + segment(id),
    taskRecovery: (id: string) => "/api/v1/work/tasks/" + segment(id) + "/recovery",
    taskState: (id: string) => "/api/v1/work/tasks/" + segment(id) + "/state",
    taskOutcome: (id: string) => "/api/v1/work/tasks/" + segment(id) + "/outcomes",
    taskEvidence: (id: string, evidenceId?: string) => "/api/v1/work/tasks/" + segment(id) + "/evidence" + (evidenceId ? "/" + segment(evidenceId) : ""),
    taskReview: (taskId: string, outcomeId: string) => "/api/v1/work/tasks/" + segment(taskId) + "/outcomes/" + segment(outcomeId) + "/review",
    taskReviewReceipt: (taskId: string, outcomeId: string) => "/api/v1/work/tasks/" + segment(taskId) + "/outcomes/" + segment(outcomeId) + "/review/receipt",
    reviewAssignments: "/api/v1/work/review-assignments",
    handovers: "/api/v1/transactions/handovers",
    handover: (id: string) => "/api/v1/transactions/handovers/" + segment(id),
    handoverPacket: (id: string) => "/api/v1/transactions/handovers/" + segment(id) + "/packet",
    handoverReceipt: (id: string) => "/api/v1/transactions/handovers/" + segment(id) + "/receipt",
    handoverAccept: (id: string) => "/api/v1/transactions/handovers/" + segment(id) + "/accept",
    handoverEvidence: (id: string, evidenceId: string) => "/api/v1/transactions/handovers/" + segment(id) + "/packet/evidence/" + segment(evidenceId),
    taskHandover: (id: string) => "/api/v1/transactions/tasks/" + segment(id) + "/handover",
    credentialChallenge: "/api/v1/identity/credential/challenge",
    credentialExchange: "/api/v1/identity/credential/exchange",
  },
}
