/**
 * Frontend wire contracts cross-checked against backend/app/journey_api.py,
 * work_api.py and transaction_api.py. Backend authorization remains authoritative.
 */
export type DiscoveryPage<T> = { items: T[]; next_cursor: string | null }

export type JourneyContract = {
  id: string
  stakeholder_id: string
  intent_type: string
  journey_key: string
  state: string
  next_action: string
  intent?: Record<string, unknown>
  created_at?: string
  updated_at?: string
}

export type TaskContract = {
  id: string
  journey_id: string
  network_id?: string | null
  assigned_to?: string | null
  task_type?: string
  title: string
  state: string
  quantity?: number | null
  unit?: string | null
  location?: string | null
  due_at?: string | null
  evidence_required: string[]
  created_at?: string
  updated_at?: string
}

export type EvidenceContract = {
  id: string
  task_id: string
  content_hash: string
  storage_status: string
  evidence_type: "PHOTO" | "DOCUMENT" | "NOTE" | "MEASUREMENT"
  size_bytes: number
}

export type ReviewAssignmentContract = {
  outcome_id: string
  task_id: string
  title: string
  state: string
}

export type OutcomeClaimContract = {
  id: string
  task_id: string
  state: string
  manifest_digest: string
}

export type RecoveryContract = {
  task_id: string
  state: string
  evidence: EvidenceContract[]
  outcome: OutcomeClaimContract | null
  handover: HandoverProposalContract | null
  physical_outcome_verified: false
  payable: false
}

export type ReviewItemContract = { id: string; type: string; sha256: string; bytes: number }
export type ReviewManifestContract = {
  version: number
  task_id: string
  items: ReviewItemContract[]
  required_types: string[]
}
export type DocumentaryReviewContract = {
  outcome_id: string
  task_id: string
  state: "CLAIMED" | "DOCUMENTED"
  outcome_type: string
  notes: string | null
  expected_digest: string
  manifest_digest: string
  manifest: ReviewManifestContract | null
}
export type DocumentaryReceiptContract = {
  kind: string
  receipt_state: "RECORDED"
  outcome_id: string
  task_id: string
  reviewer_id: string
  reviewer_org_id: string
  outcome_digest: string
  physical_outcome_verified: false
  payable: false
  note: string
  recorded_at: string
}

export type HandoverProposalContract = {
  id: string
  task_id: string
  from_party: string
  to_party: string
  quantity: number | null
  unit: string | null
  state: string
  packet_digest: string
}
export type HandoverPacketContract = {
  state: string
  packet_digest: string
  packet: {
    version: number
    handover_id: string
    task_id: string
    journey_id: string
    organization_id: string
    sender_id: string
    recipient_id: string
    quantity: number | null
    unit: string | null
    notes: string | null
    evidence: {
      version: number
      task_id: string
      organization_id: string
      owner_id: string
      items: ReviewItemContract[]
      required_types: string[]
    }
  }
}
export type HandoverReceiptContract = {
  kind: string
  receipt_state: string
  handover_id: string
  task_id: string
  recipient_id: string
  packet_digest: string
  note: string | null
  recorded_at: string
  current_evidence_verified: boolean
  physical_outcome_verified: false
  payable: false
}
export type IncomingHandoverContract = {
  handover_id: string
  task_id: string
  state: string
  sender_id: string
}
export type AdvisoryContract = {
  advisory_only: true
  ai: { reply?: string; available?: boolean }
  journey: { key: string; state: string; next_action: string; questions: string[] }
}
export type CommercialIdentitySessionContract = {
  user_id: string
  organization_id: string
  role: string
  access_profile?: "EPOCH_READ_ONLY" | "EPOCH_SCOPED_WRITE"
  mutation_enabled?: boolean
  session_expires?: number
  mutation_scope?: { operation: "transition" | "review" | "handover"; object_id: string }
}

/** Request payloads mirrored from backend Pydantic input models. */
export type IntentContextContract = { selected_intent?: "have" | "need" | "can" | "connect" | null; language?: "auto" | "hi" | "en" | "hi-IN" | "en-IN" }
export type JourneyStartRequest = {
  message: string
  context: IntentContextContract
}
export type TaskCreateRequest = {
  journey_id: string
  network_id?: string | null
  task_type: string
  title: string
  quantity?: number | null
  unit?: string | null
  location?: string | null
  due_at?: string | null
  evidence_required: string[]
}
export type DocumentaryReviewRequest = { note: string; expected_digest: string }
export type HandoverCreateRequest = {
  to_party: string
  quantity?: number | null
  unit?: string | null
  evidence_id?: string | null
  evidence_ids?: string[] | null
  notes?: string | null
}
export type HandoverAcceptRequest = { expected_digest?: string | null; notes?: string | null }

export type ForestContextContract = { id: string; name: string; kind: string }
export type ObservationSubmitRequest = {
  client_event_id: string
  kind: "SMOKE" | "FLAME" | "HEAT" | "OTHER"
  observed_at: string
  note: string
  simulated: true
}
export type ObservationHistoryItem = {
  id: string
  client_event_id: string
  kind: "SMOKE" | "FLAME" | "HEAT" | "OTHER"
  observed_at: string
  received_at: string
  note: string
  payload_sha256: string
}
export type ObservationHistoryContract = {
  unit_id: string
  draft_scope_sha256: string
  items: ObservationHistoryItem[]
  has_more: boolean
  simulated: true
  operational_incident: false
}
export type ObservationSubmitReceipt = {
  id: string
  client_event_id: string
  kind: "SMOKE" | "FLAME" | "HEAT" | "OTHER"
  observed_at: string
  payload_sha256: string
  simulated: true
  status: "OBSERVATION_ONLY"
}
export type WildfireReviewRequest = {
  decision: "SIMULATED_FIRE_SUPPORTED" | "DISMISSED"
  reason: string
  source_digest: string
}
export type ReviewedCandidateContract = {
  observation_id: string
  kind: "SMOKE" | "FLAME" | "HEAT"
  observed_at: string
  reviewed_at: string
  source_digest: string
  reason: string
  status: "REVIEWED_SYNTHETIC_CANDIDATE"
}
export type ReviewedCandidatePage = {
  unit_id: string
  items: ReviewedCandidateContract[]
  has_more: boolean
  simulated: true
  operational_incident: false
  response_authorized: false
}
export type DossierReceiptContract = {
  id: string
  digest: string
  payload: unknown
  created_at?: string
  review_requested_at?: string | null
  phase?: "DRAFT"
  review_requested?: boolean
  simulated?: true
  physical_activation_authorized?: false
}
export type DossierReviewRequest = {
  digest: string
  decision: "READY_FOR_SYNTHETIC_ASSESSMENT" | "RETURN_FOR_CORRECTION"
  reason: string
}

export type ForestObservationQueueItem = {
  id: string
  kind: "SMOKE" | "FLAME" | "HEAT" | "OTHER"
  observed_at: string
  note: string
  payload_sha256: string
}

export type JourneyAdvanceRequest = { state: string; next_action: string }
export type TaskStateRequest = { state: string }
export type OutcomeCreateRequest = {
  outcome_type: string
  evidence_id?: string | null
  evidence_ids?: string[] | null
  notes?: string | null
}

export type DossierDraftRequest = {
  request_key: string
  virtual_site: string
  purpose: string
  virtual_sets: number
  engineering_input?: Record<string, unknown> | null
  engineering_input_sha256?: string | null
  qualification_input?: OEMQualificationRequest | null
  diagnostic_candidate_indices?: number[] | null
  lifecycle_input?: LifecyclePlanRequest | null
  commissioning_input?: CommissioningRequest | null
}
export type DossierRequestReview = { digest: string }

export type LifecycleOpenRequest = { source_digest: string; reason: string }
export type LifecycleAssignRequest = { source_digest: string; assigned_to: string; assignment_kind: string; reason: string }
export type LifecycleExecutionRequest = { source_digest: string; outcome: string; note: string }
export type LifecycleCloseRequest = { execution_digest: string; reason: string }
export type LifecycleRecoveryRequest = { execution_digest: string; assessment_kind: string; note: string }
export type LifecycleActionRequest = LifecycleOpenRequest | LifecycleAssignRequest | LifecycleExecutionRequest | LifecycleCloseRequest | LifecycleRecoveryRequest

export type SiteDesignLoadLine = {
  function: string
  quantity: number
  existing_quantity: number
  watts_per_unit: number | null
  hours_per_day: number | null
  unit_cost_inr: number | null
  annual_maintenance_inr_per_unit: number | null
}
export type SiteDesignRequest = {
  site_reference: string
  input_basis: "SYNTHETIC_SCENARIO" | "UNVERIFIED_PLANNING_INPUT"
  equipment: SiteDesignLoadLine[]
  conversion_efficiency: number | null
  peak_coincidence_assessed?: false
  autonomy_days: number | null
  battery_usable_fraction: number | null
  battery_derating_fraction: number | null
  battery_nominal_voltage_v: number | null
  worst_month_sun_hours: number | null
  pv_system_efficiency: number | null
  telemetry_events_per_day: number | null
  bytes_per_event: number | null
  outage_days: number | null
  telemetry_overhead_factor: number | null
  video_stream_count: number | null
  video_bitrate_kbps_per_stream: number | null
  video_recording_hours_per_day: number | null
  video_retention_days: number | null
  video_transmit: boolean | null
  installation_inr: number | null
  annual_connectivity_inr: number | null
  annual_service_inr: number | null
  annual_other_inr: number | null
  analysis_years: number | null
}
export type PreparednessPreviewRequest = {
  profile: "central-dry" | "steep-remote" | "community-mosaic"
  budget_inr: number
}
export type EcologyPreviewRequest = {
  fixture: "soil-stock" | "flux-complete" | "flux-incomplete"
}

export type DeviceRegisterRequest = {
  key_id: string
  operator: string
  device: "camera-01" | "gas-01" | "weather-01"
  public_key_hex: string
}
export type DeviceDecisionRequest = { digest: string }
export type GatewayRegisterRequest = {
  key_id: string
  operator_id: string
  gateway_id: string
  public_key_hex: string
}
export type GatewayDecisionRequest = { binding_sha256: string }

/** Read models emitted by backend device_health.py, equipment_workspace.py,
 * gateway_workspace.py and spatial_workspace.py. */
export type DeviceHealthStatus = "KEY_INACTIVE" | "HISTORICAL_TIME_UNKNOWN" | "NO_RECEIPTS" | "TIME_UNKNOWN" | "RECENT_RECEIPT" | "STALE_RECEIPT"
export type DeviceHealthItem = {
  key_id: string
  device: string
  active: boolean
  set_id: string
  set_label: string
  last_received_at: string | null
  receipt_count: number
  status: DeviceHealthStatus
}
export type DeviceHealthSnapshot = {
  items: DeviceHealthItem[]
  continuity: {
    basis: "VISIBLE_SYNTHETIC_RECEIPTS_ONLY"
    visible_device_count: number
    partial_scope: boolean
    reception_counts: Record<DeviceHealthStatus, number>
    state: "NO_VISIBLE_DEVICES" | "RECEPTION_REVIEW_REQUIRED" | "RECENT_RECEIPTS_IN_VISIBLE_SCOPE"
    physical_connectivity: null
    power_supply: null
    battery_charge_percent: null
    edge_queue_depth: null
    maintenance_required: null
    physical_health_verified: false
    operational_readiness_verified: false
  }
  has_more: boolean
  as_of: string
  fresh_seconds: number
  simulated: true
  physical_health_verified: false
  physical_activation_authorized: false
}
export type EquipmentDeviceRecord = {
  key_id: string
  device: string
  status: string
  can_measure: boolean
  can_approve: boolean
  can_revoke: boolean
  digest: string | null
}
export type EquipmentSetRecord = {
  id: string
  label: string
  can_register: boolean
  devices: EquipmentDeviceRecord[]
  devices_has_more: boolean
}
export type EquipmentWorkspaceContract = {
  items: EquipmentSetRecord[]
  has_more: boolean
  simulated: true
  physical_activation_authorized: false
}
export type GatewayReceiptContract = {
  run: string
  sequence: number
  received_at: string
  payload_sha256: string
  capture_sha256: string
}
export type GatewayKeyRecord = {
  key_id: string
  gateway_id: string
  operator_id: string
  status: "REVOKED" | "APPROVED" | "PENDING"
  can_approve: boolean
  can_revoke: boolean
  binding_sha256: string | null
  latest_verified_receipt: GatewayReceiptContract | null
  reception_status: DeviceHealthStatus
  physical_connectivity: null
  edge_queue_depth: null
  physical_health_verified: false
}
export type GatewaySetRecord = {
  id: string
  label: string
  can_register: boolean
  keys: GatewayKeyRecord[]
  keys_has_more: boolean
}
export type GatewayWorkspaceContract = {
  unit_id: string
  items: GatewaySetRecord[]
  has_more: boolean
  as_of: string
  simulated: true
  physical_activation_authorized: false
  physical_health_verified: false
}
export type SpatialBoundsContract = { xmin: number; ymin: number; xmax: number; ymax: number }
export type SpatialPointContract = { id: string; label: string; x: number; y: number }
export type SpatialWorkspaceContract = {
  unit_id: string
  grid: "ARANYA-SYNTHETIC-LOCAL-GRID/1"
  bounds: SpatialBoundsContract
  items: SpatialPointContract[]
  has_more: boolean
  simulated: true
  geographic_location_verified: false
  physical_activation_authorized: false
}

export type SyntheticMeasurementContract = {
  channel: "air_temperature" | "relative_humidity" | "wind_speed" | "rain_rate" | "pm2_5" | "carbon_monoxide"
  unit: string
  value: number
  uncertainty: number
  calibration_ref: string
  quality: "SIMULATED_OK" | "SUSPECT" | "INVALID"
}
export type MeasurementFrameContract = {
  sequence: number
  observed_at: string
  received_at: string | null
  payload_sha256: string
  measurements: SyntheticMeasurementContract[]
}
export type GatewayDiagnosticFrameContract = {
  sequence: number
  observed_at: string
  received_at: string | null
  payload_sha256: string
  infrastructure_diagnostics: {
    profile: "SYNTHETIC-INFRA-1"
    quality: "SIMULATED_OK" | "SUSPECT" | "INVALID"
    supply_voltage_v: number | null
    battery_charge_percent: number | null
    solar_input_w: number | null
    link_state: "CONNECTED" | "DISCONNECTED" | "UNKNOWN"
    signal_strength_dbm: number | null
    storage_free_percent: number | null
    queue_pending: number | null
    queue_blocked: number | null
  }
}
export type MeasurementPageContract = {
  items: MeasurementFrameContract[]
  diagnostics: GatewayDiagnosticFrameContract[]
  scanned: number
  has_more: boolean
  next_after: number | null
  set_id: string
  key_id: string
  device: "camera-01" | "gas-01" | "weather-01"
  run: string
  credential_active: boolean
  simulated: true
  physical_calibration_verified: false
  physical_activation_authorized: false
}

export type LifecycleStageContract = "REVIEWED_CANDIDATE" | "INCIDENT_OPENED" | "RESPONSE_ASSIGNED" | "EXECUTION_DECLARED" | "EXECUTION_INCOMPLETE" | "CLOSED" | "RECOVERY_ASSESSMENT_DECLARED"
export type LifecycleNextActionContract = "OPEN_INCIDENT" | "ASSIGN_RESPONSE" | "RECORD_EXECUTION" | "CLOSE_INCIDENT" | "ASSESS_RECOVERY"
export type LifecycleRowContract = {
  observation_id: string
  kind: "SMOKE" | "FLAME" | "HEAT"
  observed_at: string
  stage: LifecycleStageContract
  next_action: LifecycleNextActionContract | null
  source_digest: string
  execution_digest: string | null
  assessment_kind: "BASELINE_REQUIRED" | "MONITORING_PLAN_REQUIRED" | "SPECIALIST_REVIEW_REQUIRED" | null
}
export type LifecycleSnapshotContract = {
  unit_id: string
  items: LifecycleRowContract[]
  has_more: boolean
  simulated: true
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
  ecological_outcome_verified: false
}

export type DesignSnapshotContract = {
  contract: "ARANYA-ASU-DESIGN/1"
  input_sha256: string
  input: SiteDesignRequest
  result: { equipment: Record<string, unknown>[]; [key: string]: unknown }
}
export type DesignExportContract = {
  contract: "ARANYA-ASU-DESIGN/1"
  dossier_id: string
  dossier_sha256: string
  unit_id: string
  engineering: DesignSnapshotContract
  qualification?: Record<string, unknown>
  diagnostics?: Record<string, unknown>
  lifecycle?: Record<string, unknown>
  commissioning?: Record<string, unknown>
  simulated: true
  procurement_authorized_inr: 0
  physical_activation_authorized: false
}

export type SpecialistReviewCodeContract =
  | "INDEPENDENT_OBSERVATION_REVIEW"
  | "CREDENTIAL_REVIEW"
  | "MEASUREMENT_QUALITY_REVIEW"
  | "EVIDENCE_COVERAGE_REVIEW"
  | "NUMERIC_EVIDENCE_UNAVAILABLE"
  | "SCIENTIFIC_METHOD_NOT_APPROVED"
export type SpecialistTriageContract = {
  contract: "ARANYA-SPECIALIST-TRIAGE/1"
  source_manifest_sha256: string
  mandatory_review_codes: SpecialistReviewCodeContract[]
  deterministic_first: SpecialistReviewCodeContract
  model_status: "DISABLED" | "FALLBACK_CAPACITY" | "ADVISORY_CHOICE" | "FALLBACK_UNAVAILABLE_OR_INVALID"
  model_suggestion: SpecialistReviewCodeContract | null
  human_authority_required: true
  simulated: true
  danger_score: null
  operational_incident: false
  physical_activation_authorized: false
}
export type SpatialAssessmentContract = {
  set_id: string
  run: string
  grid: "ARANYA-SYNTHETIC-LOCAL-GRID/1"
  current_set_position: { x: number; y: number }
  position_at_event_verified: false
  evidence: Record<string, unknown>[]
  receipt_count: number
  measurement_count: number
  suspect_or_invalid_count: number
  pending_independent_reviews: number
  assessment_state: "REVIEW_REQUIRED" | "SYNTHETIC_SIGNALS_REVIEWED" | "MEASUREMENTS_ONLY" | "NO_CANDIDATE_EVIDENCE"
  algorithm: "DETERMINISTIC_EVIDENCE_ASSEMBLY/1"
  scientific_inputs: Record<string, unknown>
  advisory: Record<string, unknown> & { source_manifest_sha256: string }
  specialist_triage: SpecialistTriageContract
  confidence: null
  simulated: true
  operational_incident: false
  physical_activation_authorized: false
  satellite_comparison?: Record<string, unknown>
}
export type AdvisoryTaskEventContract = {
  event_no: number
  state: "QUEUED" | "RUNNING" | "RETRY_READY" | "ESCALATED" | "COMPLETED"
  attempt: number
  recorded_at: string
  lease_until: string | null
  algorithm: string | null
  source_sha256: string | null
  report_sha256: string | null
}
export type AdvisoryTaskHistoryContract = {
  contract: "ARANYA-ADVISORY-TASK-HISTORY/1"
  unit_id: string
  set_id: string
  run: string
  state: "NO_RECORDED_TASK" | "QUEUED" | "RUNNING" | "RETRY_READY" | "ESCALATED" | "COMPLETED"
  events: AdvisoryTaskEventContract[]
  simulated: true
  operational_incident: false
  physical_activation_authorized: false
}

export type DossierQueueContract = {
  items: DossierReceiptContract[]
  has_more: boolean
  simulated: true
  physical_activation_authorized?: false
}
export type WildfireReviewQueueContract = {
  unit_id: string
  items: ForestObservationQueueItem[]
  has_more: boolean
  simulated: true
  operational_incident: false
  response_authorized: false
}

export type OemEvidenceKindContract = "CATALOGUE" | "MANUAL" | "INTERFACE_PROFILE" | "CERTIFICATE" | "CALIBRATION" | "GOLDEN_SAMPLE" | "TEST_REPORT" | "QUOTE" | "VENDOR_AUTHORIZATION" | "ASSET_RECORD" | "SITE_SURVEY"
export type OemEvidenceRefContract = {
  kind: OemEvidenceKindContract
  reference: string
  revision: string
  source_date: string
  document_sha256: string | null
}
export type OemEquipmentCandidateContract = {
  function: string
  manufacturer: string
  model: string
  sku: string | null
  firmware: string | null
  origin_declaration: string | null
  quantity: number
  acquisition: "EXISTING_ASSET" | "NEW_CANDIDATE"
  interface_profile: string | null
  certification_applicability: "UNKNOWN" | "DECLARED_APPLICABLE" | "DECLARED_NOT_APPLICABLE"
  applicability_reason: string | null
  evidence: OemEvidenceRefContract[]
}
export type OEMQualificationRequest = {
  basis: "SYNTHETIC_SCENARIO" | "UNVERIFIED_DECLARATION"
  candidates: OemEquipmentCandidateContract[]
}
export type CommissioningCheckContract = {
  kind: "ASSET_IDENTITY" | "INSTALLATION_INSPECTION" | "CALIBRATION" | "FUNCTIONAL_TEST" | "INDEPENDENT_ACCEPTANCE"
  disposition: "DECLARED_PASS" | "DECLARED_FAIL" | "DECLARED_NOT_APPLICABLE"
  evidence: OemEvidenceRefContract | null
  reason: string | null
}
export type CommissioningAssetContract = {
  candidate_index: number
  serial_number: string
  asset_tag: string
  declared_firmware: string | null
  declaration_date: string
  checks: CommissioningCheckContract[]
}
export type CommissioningRequest = {
  basis: OEMQualificationRequest["basis"]
  assets: CommissioningAssetContract[]
}
export type LifecycleTaskPlanContract = {
  kind: "COMMISSIONING" | "CALIBRATION" | "INSPECTION" | "PREVENTIVE_SERVICE" | "WARRANTY_REVIEW" | "REPLACEMENT_REVIEW"
  target_date: string | null
  evidence_index: number | null
  responsibility: string | null
}
export type LifecycleCandidatePlanContract = {
  candidate_index: number
  tasks: LifecycleTaskPlanContract[]
}
export type LifecyclePlanRequest = {
  planning_date: string
  candidates: LifecycleCandidatePlanContract[]
}
