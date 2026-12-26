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
  intent: Record<string, unknown>
  created_at: string
  updated_at: string
}

export type JourneyListItemContract = {
  id: string
  stakeholder_id: string
  intent_type: string
  journey_key: string
  state: string
  next_action: string
}
export type JourneyPageContract = DiscoveryPage<JourneyListItemContract>

export type TaskContract = {
  id: string
  journey_id: string
  network_id: string | null
  assigned_to: string | null
  task_type: string
  title: string
  state: string
  quantity: number | null
  unit: string | null
  location: string | null
  due_at: string | null
  evidence_required: string[]
  created_at: string
  updated_at: string
}

export type TaskListItemContract = {
  id: string
  journey_id: string
  title: string
  state: string
  evidence_required: string[]
}
export type TaskPageContract = DiscoveryPage<TaskListItemContract>

export type EvidenceContract = {
  id: string
  task_id: string
  content_hash: string
  storage_status: "DB_STORED"
  evidence_type: "PHOTO" | "DOCUMENT" | "NOTE" | "MEASUREMENT"
  size_bytes: number
}

export type ReviewAssignmentContract = {
  outcome_id: string
  task_id: string
  title: string
  state: string
}
export type ReviewAssignmentPageContract = DiscoveryPage<ReviewAssignmentContract>

export type RecoveryOutcomeContract = {
  id: string
  task_id: string
  state: string
  manifest_digest: string
}
export type OutcomeClaimContract = {
  id: string
  task_id: string
  outcome_type: string
  state: "CLAIMED"
  evidence_id: string | null
  manifest_digest: string | null
  notes: string | null
  created_at: string
}

export type RecoveryHandoverContract = {
  id: string
  task_id: string
  from_party: string
  to_party: string
  quantity: number | null
  unit: string | null
  state: string
  packet_digest: string
}
export type RecoveryContract = {
  task_id: string
  state: string
  evidence: EvidenceContract[]
  outcome: RecoveryOutcomeContract | null
  handover: RecoveryHandoverContract | null
  physical_outcome_verified: false
  payable: false
}

export type ReviewItemContract = { id: string; type: string; sha256: string; bytes: number }
export type ReviewManifestContract = {
  version: 2
  task_id: string
  organization_id: string
  owner_id: string
  items: ReviewItemContract[]
  required_types: string[]
}
export type DocumentaryReviewContract = {
  outcome_id: string
  task_id: string
  state: "CLAIMED" | "DOCUMENTED"
  outcome_type: string
  notes: string | null
  evidence_id: string
  content_hash: string
  expected_digest: string
  manifest_digest: string | null
  manifest: ReviewManifestContract | null
}
export type OutcomeReviewReceiptContract = {
  outcome_id: string
  state: string
  outcome_digest: string
  physical_outcome_verified: false
  payable: false
}
export type DocumentaryReceiptContract = {
  kind: "documentary_review"
  receipt_state: "RECORDED"
  outcome_id: string
  task_id: string
  reviewer_id: string
  reviewer_org_id: string
  outcome_digest: string
  evidence_id: string
  content_hash: string
  note: string
  recorded_at: string
  manifest_version: number
  current_evidence_verified: false
  historical_authority_verified: false
  physical_outcome_verified: false
  payable: false
}

export type HandoverProposalContract = {
  id: string
  task_id: string
  from_party: string
  to_party: string
  quantity: number | null
  unit: string | null
  evidence_id: string | null
  state: string
  packet_digest: string | null
}
export type HandoverAcceptanceContract = { id: string; state: "ACCEPTED"; accepted_by: string; accepted_at: string }
export type HandoverEvidenceManifestItemContract = { id: string; type: string; sha256: string; bytes: number }
export type HandoverEvidenceManifestContract = {
  version: 2
  task_id: string
  organization_id: string
  owner_id: string
  items: HandoverEvidenceManifestItemContract[]
  required_types: string[]
}
export type HandoverPacketBodyContract = {
  version: 1
  handover_id: string
  task_id: string
  journey_id: string
  organization_id: string
  sender_id: string
  recipient_id: string
  quantity: number | null
  unit: string | null
  notes: string | null
  evidence: HandoverEvidenceManifestContract
}
export type HandoverPacketContract = {
  state: string
  packet_digest: string
  packet: HandoverPacketBodyContract
}
export type HandoverReceiptContract = {
  kind: "handover_acknowledgement"
  receipt_state: "RECORDED"
  handover_id: string
  task_id: string
  recipient_id: string
  packet_digest: string
  note: string | null
  recorded_at: string
  current_evidence_verified: false
  historical_authority_verified: false
  physical_outcome_verified: false
  payable: false
}
export type IncomingHandoverContract = {
  handover_id: string
  task_id: string
  state: string
  sender_id: string
}
export type IncomingHandoverPageContract = DiscoveryPage<IncomingHandoverContract>
export type AdvisoryContract = {
  advisory_only: true
  ai: { reply?: string; available?: boolean }
  journey: { key: string; state: string; next_action: string; questions: string[] }
}
export type MutationScopeContract = { operation: "transition" | "review" | "handover"; object_id: string }
export type CommercialIdentitySessionContract = {
  user_id: string
  organization_id: string
  role: string
  access_profile?: "EPOCH_READ_ONLY" | "EPOCH_SCOPED_WRITE"
  mutation_enabled?: boolean
  session_expires?: number
  mutation_scope?: MutationScopeContract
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
  received_at: string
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
  payload: Record<string, unknown>
  created_at: string
  review_requested_at: string | null
  phase: "DRAFT"
  review_requested: boolean
  simulated: true
  physical_activation_authorized: false
}
export type DossierReviewReceiptContract = {
  reviewed_by: string
  digest: string
  decision: "READY_FOR_SYNTHETIC_ASSESSMENT" | "RETURN_FOR_CORRECTION"
  reason: string
  reviewed_at: string
  dossier_id: string
  phase: "DRAFT"
  simulated: true
  physical_activation_authorized: false
}

export type DossierReviewRequest = {
  digest: string
  decision: "READY_FOR_SYNTHETIC_ASSESSMENT" | "RETURN_FOR_CORRECTION"
  reason: string
}

export type ForestObservationQueueResponse = {
  simulated: true
  items: ForestObservationQueueItem[]
  has_more: boolean
}

export type WildfireReviewReceiptContract = {
  observation_id: string
  reviewed_by: string
  decision: "SIMULATED_FIRE_SUPPORTED" | "DISMISSED"
  reason: string
  source_digest: string
  reviewed_at: string
  simulated: true
  operational_incident: false
}

export type ForestObservationQueueItem = {
  id: string
  kind: "SMOKE" | "FLAME" | "HEAT"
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
  engineering_input?: SiteDesignRequest | null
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
  result: Omit<SiteDesignPreviewResponse, "unit_id" | "input_sha256" | "simulated" | "persisted" | "offline_interoperability"> & { equipment: SiteDesignEquipmentResultContract[] }
}
export type DesignExportContract = {
  contract: "ARANYA-ASU-DESIGN/1"
  dossier_id: string
  dossier_sha256: string
  unit_id: string
  engineering: DesignSnapshotContract
  qualification?: QualificationSnapshotContract
  diagnostics?: DossierDiagnosticSnapshotContract
  lifecycle?: AssetLifecycleSnapshotContract
  commissioning?: CommissioningSnapshotContract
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

export type AdvisoryEvidenceMeasurementContract = {
 channel:"air_temperature"|"relative_humidity"|"wind_speed"|"rain_rate"|"pm2_5"|"carbon_monoxide"
 unit:string;value:number;uncertainty:number;calibration_ref:string;
 quality:"SIMULATED_OK"|"SUSPECT"|"INVALID"
}
export type AdvisoryEvidenceObservationContract = {
 observation_id:string;kind:"SMOKE"|"FLAME"|"HEAT"|"OTHER";
 source_digest:string;review_status:"PENDING_INDEPENDENT_REVIEW"|"SIMULATED_FIRE_SUPPORTED"|"DISMISSED"
}
export type AdvisoryEvidenceReceiptContract = {
 key_id:string;device:"camera-01"|"gas-01"|"weather-01";sequence:number;
 payload_sha256:string;observed_at:string;credential_active:boolean;
 measurements:AdvisoryEvidenceMeasurementContract[];
 observation:AdvisoryEvidenceObservationContract|null
}
export type AdvisoryInventoryContract = {
 receipt_count:number;observed_device_roles:string[];missing_device_roles:string[];inactive_receipt_count:number
}
export type AdvisoryQualityContract = {
 measurement_count:number;quality_counts:Record<"SIMULATED_OK"|"SUSPECT"|"INVALID",number>;
 measurement_state:"NO_NUMERIC_EVIDENCE"|"QUALITY_REVIEW_REQUIRED"|"SYNTHETIC_VALUES_ONLY"
}
export type AdvisoryReviewContract = {
 observation_count:number;
 review_counts:Record<"PENDING_INDEPENDENT_REVIEW"|"SIMULATED_FIRE_SUPPORTED"|"DISMISSED",number>;
 review_state:"HUMAN_REVIEW_REQUIRED"|"SYNTHETIC_REVIEW_RECORDED"|"NO_INJECTED_CANDIDATE"
}
export type AdvisoryOrchestrationContract = {
 version:"ARANYA-BOUNDED-ADVISORY/2";mode:"DETERMINISTIC_SIMULATION";
 completed:string[];dependencies:Record<string,string[]>;
 worker_output_sha256:Record<string,string>;external_tools:false;human_authority_required:true
}
export type AdvisoryEvidenceReportContract = {
 algorithm:"ARANYA-EVIDENCE-ADVISORY/3";source_manifest_sha256:string;confidence:null;
 operational_incident:false;physical_activation_authorized:false;
 inventory:AdvisoryInventoryContract;quality:AdvisoryQualityContract;review:AdvisoryReviewContract;
 orchestration:AdvisoryOrchestrationContract;consistency:"PASSED"
}
export type ScientificChannelContract = {
 unit:string;usable_synthetic:number;suspect:number;invalid:number;inactive_credential:number;
 state:"SYNTHETIC_INPUT_AVAILABLE"|"QUALITY_OR_CREDENTIAL_REVIEW_REQUIRED"|"NO_EVIDENCE"
}
export type ScientificInputInventoryContract = {
 contract:"ARANYA-SCIENTIFIC-INPUT-INVENTORY/1";
 channels:Record<"air_temperature"|"relative_humidity"|"wind_speed"|"rain_rate"|"pm2_5"|"carbon_monoxide",ScientificChannelContract>;
 method_status:"HOLD_NO_APPROVED_METHOD";method_reference:null;method_version:null;
 scientific_validation_verified:false;physical_calibration_verified:false;danger_score:null;
 operational_incident:false;physical_activation_authorized:false;simulated:true;
 source_manifest_sha256:string;
 temporal_review:TemporalReviewContextContract
}
export type TemporalReviewContextContract = {
 contract:"ARANYA-SYNTHETIC-TEMPORAL-REVIEW/1";window_seconds:300;
 eligible_observation_count:number;excluded_counts:{no_signal:number;inactive_credential:number;dismissed:number};
 pair_count:number;pairs:{observation_ids:[string,string];device_roles:[string,string];separation_seconds:number}[];
 pair_details_truncated:boolean;acquisition_independence_verified:false;
 position_at_event_verified:false;scientific_validation_verified:false;danger_score:null;
 operational_incident:false;physical_activation_authorized:false;simulated:true
}

export type SpatialAssessmentContract = {
  set_id: string
  run: string
  grid: "ARANYA-SYNTHETIC-LOCAL-GRID/1"
  current_set_position: { x: number; y: number }
  position_at_event_verified: false
  evidence: AdvisoryEvidenceReceiptContract[]
  receipt_count: number
  measurement_count: number
  suspect_or_invalid_count: number
  pending_independent_reviews: number
  assessment_state: "REVIEW_REQUIRED" | "SYNTHETIC_SIGNALS_REVIEWED" | "MEASUREMENTS_ONLY" | "NO_CANDIDATE_EVIDENCE"
  algorithm: "DETERMINISTIC_EVIDENCE_ASSEMBLY/1"
  scientific_inputs: ScientificInputInventoryContract
  advisory: AdvisoryEvidenceReportContract
  specialist_triage: SpecialistTriageContract
  confidence: null
  simulated: true
  operational_incident: false
  physical_activation_authorized: false
  satellite_comparison?: Record<string, unknown> | null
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

export type EngineeringDossierExportContract = {
  contract: string
  dossier_id: string
  dossier_sha256: string
  unit_id: string
  engineering: Record<string, unknown>
  qualification?: Record<string, unknown> | null
  diagnostics?: Record<string, unknown> | null
  lifecycle?: Record<string, unknown> | null
  commissioning?: Record<string, unknown> | null
  simulated: true
  procurement_authorized_inr: 0
  physical_activation_authorized: false
}

export type DossierQueueContract = {
  items: DossierReceiptContract[]
  has_more: boolean
  simulated: true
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

 
// Backend response contracts: site_design_api.py, hierarchy_bom.py and
// the OEM/commissioning/lifecycle snapshot builders. All values are
// declarations or synthetic previews; false/zero/HOLD boundaries are literal.
export type SiteDesignEquipmentResultContract = {
 function:string; quantity:number|null; existing_quantity:number|null; new_quantity:number|null;
 daily_load_wh:number|null; incremental_equipment_inr:number|null; annual_maintenance_inr:number|null
}
export type OfflineOemProfileContract = {
 profile:string; equipment_function:string; manufacturer:string; model:string; interface:string;
 source:string; source_revision:string; component_only:boolean;
 evidence_basis:"OFFLINE_SYNTHETIC_ONLY"; physical_acceptance_verified:false
}
export type OfflineOemCatalogContract = {
 contract:"ARANYA-ASU-OEM-INTEROPERABILITY/1"; profiles:OfflineOemProfileContract[];
 physical_activation_authorized:false
}
export type SiteDesignPreviewResponse = {
 standard:string; mode:"SITE_PLANNING_ONLY"; site_reference:string; input_basis:SiteDesignRequest["input_basis"];
 equipment:SiteDesignEquipmentResultContract[]; missing_equipment_functions:string[];
 daily_load_wh:number|null; daily_source_wh:number|null; battery_usable_wh:number|null;
 battery_rated_wh:number|null; battery_rated_ah:number|null; pv_minimum_model_wp:number|null;
 telemetry_daily_bytes:number|null; telemetry_outage_storage_bytes:number|null; video_daily_bytes:number|null;
 video_retention_storage_bytes:number|null; combined_daily_transmitted_bytes:number|null;
 average_transmitted_bps:number|null; peak_link_capacity_bps:null; peak_power_w:null;
 incremental_capex_inr:number|null; annual_opex_inr:number|null;
 undiscounted_partial_lifecycle_cost_inr:number|null; cost_exclusions:string[];
 engineering_approval:false; procurement_authorized_inr:0; physical_activation_authorized:false;
 field_activation:"HOLD_PENDING_EXTERNAL_QUALIFICATION"; unit_id:string; input_sha256:string;
 simulated:true; persisted:false; offline_interoperability:OfflineOemCatalogContract
}
export type PreparednessScenarioResultContract = {
 scenario:string; failed_groups:string[]; monitored:string[]; ready:string[]; unserved:string[];
 readiness_assignment:Record<string,string>; covered_ready_weight:number; demand_weight:number;
 coverage_basis_points:number
}
export type PreparednessPreviewResponse = {
 contract:"ARANYA-SYNTHETIC-PREPAREDNESS/1"; unit_id:string;
 profile:PreparednessPreviewRequest["profile"]; budget_inr:number;
 fixture_sha256:string; input_sha256:string; result_sha256:string;
 source_basis:"SERVER_OWNED_FICTIONAL_FIXTURE"; independently_verified:false;
 simulated:true; persisted:false; engineering_approval:false; procurement_authorized_inr:0;
 physical_activation_authorized:false;
 result:{
  status:"INFEASIBLE"|"OPTIMAL_WITHIN_MODEL"; synthetic:true; budget_inr:number;
  examined:number; feasible:number; authorises_procurement:false; authorises_operations:false;
  conservation_screened:true; excluded_for_impact:Record<string,string>; habitat_evidence_ref:string;
  authorises_conservation_claims:false; planning_evidence_ref:string; planning_only:true;
  authorises_dispatch:false; model:"wildfire-preparedness-v1";
  selected?:string[]; cost_inr?:number; weighted_coverage?:number; total_weight?:number;
  covered_zones?:string[]; uncovered_zones?:string[]; declared_group_counts?:Record<string,number>;
  footprint_m2?:number; new_installations?:number; required_connectivity_preserved?:true;
  scenario_assessment?:{worst_case_basis_points:number;scenarios:PreparednessScenarioResultContract[]}
 }
}
export type EcologyReportContract = {
 contract:"ARANYA-SYNTHETIC-ECOLOGY-REVIEW/1"; kind:"soil_stock"|"flux_review";
 site:"SYN-ecology-demo"; source_sha256:string; content_sha256:string;
 source_basis:"UNVERIFIED_SYNTHETIC_FIXTURE"; status:"RESEARCH_ONLY";
 method_status:"HOLD_NO_APPROVED_METHOD"; method_reference:null; simulated:true;
 source_authenticated:false; verified:false; scientific_validation_verified:false;
 credit_eligible:false; issuance_authorized:false; external_write:false;
 external_transfer_authorized:false; physical_activation_authorized:false;
 result:{
  basis?:"FIXED_DEPTH_FINE_EARTH_DENSITY"|"SUPPLIED_HALF_HOUR_NEE";
  stock_tC_per_ha?:number; stock_change_calculated?:false; equivalent_soil_mass_applied?:false;
  uncertainty_established:false; expected_intervals?:number; accepted_intervals?:number;
  missing_or_rejected?:number; coverage_fraction?:number; observed_interval_gC_m2?:number|null;
  period_integral_gC_m2?:number|null; start_utc?:string; end_utc?:string;
  unit?:"umol_CO2_m-2_s-1"; sign?:"positive_to_atmosphere";
  status?:"SYNTHETIC_ARITHMETIC_COMPLETE"|"HOLD_INCOMPLETE_COVERAGE";
  gap_filled?:false; footprint_scaled?:false
 }
}
export type EcologyPreviewResponse = {
 contract:"ARANYA-SYNTHETIC-ECOLOGY-PREVIEW/1"; unit_id:string;
 fixture:EcologyPreviewRequest["fixture"]; scope_sha256:string;
 fixture_basis:"SERVER_OWNED_FICTIONAL_FIXTURE"; simulated:true; persisted:false;
 external_transfer_authorized:false; physical_activation_authorized:false; report:EcologyReportContract
}
export type QualificationSnapshotContract = {
 contract:"ARANYA-ASU-OEM-EVIDENCE/1"; engineering_input_sha256:string;
 declaration:OEMQualificationRequest; declaration_sha256:string;
 coverage:{function:string;required:number|null;declared_existing:number;declared_new:number;unallocated:number|null}[];
 document_bytes_verified:false; certifications_verified:false; commercial_terms_verified:false;
 physical_acceptance_verified:false; qualification_status:"HOLD_UNVERIFIED";
 procurement_authorized_inr:0; physical_activation_authorized:false
}
export type CommissioningSnapshotContract = {
 contract:"ARANYA-ASU-COMMISSIONING-DECLARATION/1"; qualification_sha256:string;
 engineering_input_sha256:string; declaration:CommissioningRequest;
 assets:{candidate_index:number;candidate_sha256:string;function:string;manufacturer:string;model:string;
 serial_number:string;asset_tag:string;declared_firmware:string|null;
 firmware_comparison:"UNKNOWN"|"DECLARED_MATCH"|"DECLARED_MISMATCH";
 checks:{kind:string;disposition:"UNKNOWN"|"DECLARED_PASS"|"DECLARED_FAIL"|"DECLARED_NOT_APPLICABLE";
 evidence_reference_sha256:string|null;document_bytes_verified:false;independent_verification_completed:false}[];
 physical_identity_verified:false;installation_accepted:false;calibration_verified:false;
 independent_acceptance_verified:false;status:"HOLD_UNVERIFIED"}[];
 coverage:{candidate_index:number;declared_quantity:number;declared_instances:number;unallocated_instances:number}[];
 physical_assets_verified:0;document_bytes_verified:false;independent_acceptance_verified:false;
 statutory_authorization_verified:false;physical_activation_authorized:false;procurement_authorized_inr:0;
 status:"HOLD_UNVERIFIED";commissioning_sha256:string
}
export type AssetLifecycleSnapshotContract = {
 contract:"ARANYA-ASU-LIFECYCLE-PLAN/1"; qualification_sha256:string; engineering_input_sha256:string;
 declaration:LifecyclePlanRequest;
 candidate_plans:{candidate_index:number;function:string;declared_quantity:number;candidate_sha256:string;
 declared_acquisition:"EXISTING_ASSET"|"NEW_CANDIDATE";
 tasks:{kind:string;target_date:string|null;days_from_planning_date:number|null;
 planning_status:"UNSCHEDULED"|"PAST_TARGET"|"TARGET_DATE"|"FUTURE_TARGET";
 responsibility:string|null;evidence_index:number|null;evidence_sha256:string|null;completion_verified:false}[];
 physical_asset_count:null;installed_asset_identity_verified:false;warranty_validity_verified:false}[];
 physical_assets_verified:0;maintenance_completion_verified:false;document_bytes_verified:false;
 statutory_authorization_verified:false;physical_activation_authorized:false;procurement_authorized_inr:0;
 status:"HOLD_UNVERIFIED";lifecycle_sha256:string
}
export type DossierDiagnosticSnapshotContract = {
 contract:"ARANYA-ASU-DOSSIER-DIAGNOSTICS/1";fixture_suite:"BUILTIN-SYNTHETIC-RESPONSES/1";
 selected_candidate_indices:number[];qualification_sha256:string;engineering_input_sha256:string;
 candidate_links:{candidate_index:number;candidate_sha256:string;profile:string;equipment_function:string;
 declared_candidate_quantity:number;physical_units_tested:0;declared_firmware_verified:false}[];
 manifest:{contract:string;results:unknown[];expected_profile_functions:string[];missing_profile_functions:string[];
 review_required:boolean;operational_health_verified:false;power_continuity_verified:false;
 wildfire_detection_verified:false;scientific_use_authorized:false;physical_acceptance_verified:false;
 physical_activation_authorized:false;manifest_sha256:string};
 evidence_basis:"SERVER_GENERATED_SYNTHETIC_RESPONSES";qualification_status:"HOLD_UNVERIFIED";
 physical_units_tested:0;actual_candidate_capture:false;procurement_authorized_inr:0;
 physical_acceptance_verified:false;physical_activation_authorized:false;diagnostics_sha256:string
}


/** AI advisory wire contracts; these never confer statutory or operational authority. */
export type AIHealthContract = { service: "aranya-ai"; mode: "local-first" }
export type AIIntentResultContract = {
  intent_type: "I_HAVE" | "I_NEED" | "I_CAN" | "I_WANT_TO_CONNECT" | "UNKNOWN"
  object: string | null
  quantity: string | null
  location: string | null
  goal: string | null
  language: string
  confidence: number
  missing_questions: string[]
  journey_key: string
  next_action: string
}
export type AIInterpretationContract = {
  provider: string
  model: string
  mode: "local"
  available: boolean
  reply: string
  error?: string | null
}
export type AdvisoryJourneyContract = {
  key: string
  state: "INTENT_IDENTIFIED"
  next_action: string
  questions: string[]
}
export type AIUnderstandContract = {
  intent: AIIntentResultContract
  ai: AIInterpretationContract
  advisory_only: true
  journey: AdvisoryJourneyContract
}
export type NetworkContract = {
  id: string
  name: string
  network_type: string
  description: string | null
  capabilities: string[]
  needs: string[]
  jurisdiction: string | null
  organization_id: string
  active: boolean
  created_at: string
}
export type NetworkLinkContract = {
  id: string
  source_network_id: string
  target_network_id: string
  relation: string
  status: string
}
export type NetworkMatchContract = { score: number; network: NetworkContract }


/** Metadata-only evidence object receipt; object bytes are not exposed by this API. */
export type EvidenceObjectContract = {
  id: string
  entity_id: string
  evidence_type: string
  object_uri: string
  content_hash: string
  mime_type: string | null
  size_bytes: number | null
  captured_by?: string | null
  captured_at?: string | null
  storage_status: string
}


/** Read-only synthetic ASU inventory and satellite-fixture receipt contracts. */
export type ASUSetListContract = {
  items: { id: string; label: string }[]
  has_more: boolean
  simulated: boolean
  physical_activation_authorized: boolean
}
export type SatelliteFixtureReceiptContract = {
  fixture_sha256: string
  alert_count: number
  received_at: string
  simulated: true
  official_source_verified: false
  physical_activation_authorized: false
  feedback_sent: false
}


/** Synthetic device and gateway lifecycle receipts; no physical activation authority. */
export type DeviceProvisionReceiptContract = {
  key: string
  operator: string
  device: "camera-01" | "gas-01" | "weather-01"
  pub: string
  active: boolean
  digest: string
  registered_by: string
  registered_at: string
  approved_by: string | null
  approved_at: string | null
  revoked_by: string | null
  revoked_at: string | null
  simulated: true
  physical_activation_authorized: false
}
export type GatewayKeyReceiptContract = {
  key_id: string
  organization_id: string
  unit_id: string
  set_id: string
  operator_id: string
  gateway_id: string
  public_key_hex: string
  binding_sha256: string
  registered_by: string
  registered_at: string
  approved_by: string | null
  approved_at: string | null
  revoked_by: string | null
  revoked_at: string | null
  test_approved: boolean
  simulated: true
  physical_activation_authorized: false
}
export type GatewayDiagnosticReceiptContract = {
  key_id: string
  run: string
  sequence: number
  payload_sha256: string
  capture_sha256: string
  received_at: string
  organization_id: string
  unit_id: string
  set_id: string
  actor_id: string
  gateway_id: string
  status: "DIAGNOSTIC_FIXTURE_ONLY"
  simulated: true
  credential_registry_checked: true
  current_authorization_verified: true
  physical_units_tested: 0
  observation_id: null
  operational_ingestion_authorized: false
  scientific_use_authorized: false
  physical_activation_authorized: false
}


/** Synthetic wildfire lifecycle receipts. These are exercise records, not dispatch or field evidence. */
export type SyntheticIncidentReceiptContract = {
  observation_id: string
  unit_id: string
  source_digest: string
  opened_by: string
  opened_at: string
  reason: string
  status: "OPEN_SYNTHETIC"
  simulated: true
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
}
export type SyntheticResponseAssignmentReceiptContract = {
  observation_id: string
  unit_id: string
  source_digest: string
  assigned_by: string
  assigned_to: string
  assignment_kind: "SYNTHETIC_FIELD_CHECK" | "SYNTHETIC_RESOURCE_REVIEW" | "SYNTHETIC_RECOVERY_REVIEW"
  reason: string
  assigned_at: string
  status: "ASSIGNED_SYNTHETIC"
  simulated: true
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
}
export type SyntheticExecutionReceiptContract = {
  observation_id: string
  unit_id: string
  source_digest: string
  executed_by: string
  outcome: "EXERCISE_COMPLETED" | "EXERCISE_UNABLE_TO_COMPLETE"
  note: string
  execution_digest: string
  recorded_at: string
  status: "EXECUTION_DECLARED_SYNTHETIC"
  simulated: true
  independently_verified: false
  closure_authorized: false
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
}
export type SyntheticClosureReceiptContract = {
  observation_id: string
  unit_id: string
  source_digest: string
  execution_digest: string
  closed_by: string
  reason: string
  closed_at: string
  status: "CLOSED_SYNTHETIC"
  simulated: true
  execution_digest_verified: true
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
  actual_fire_extinguished: false
  recovery_verified: false
}
export type SyntheticRecoveryAssessmentReceiptContract = {
  observation_id: string
  unit_id: string
  source_digest: string
  execution_digest: string
  closed_by: string
  assessed_by: string
  assessment_kind: "BASELINE_REQUIRED" | "MONITORING_PLAN_REQUIRED" | "SPECIALIST_REVIEW_REQUIRED"
  note: string
  assessment_digest: string
  recorded_at: string
  status: "RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC"
  simulated: true
  recovery_verified: false
  ecological_outcome_verified: false
  actual_fire_extinguished: false
  operational_incident: false
  response_authorized: false
  physical_activation_authorized: false
}


/** Root health and legacy lot-evidence/audit JSON contracts. */
export type HealthStatusContract = { status: string }
export type ServiceHealthContract = {
  status: string
  service: string
  version: string
  persistence: string
  regulatory_gate: boolean
  ai_mode: string
}
export type AuditRecordContract = {
  id: string
  action: string
  entity_id: string
  actor: string
  data: Record<string, unknown>
  occurred_at: string
}
export type LotEvidenceCreateContract = {
  id: string
  entity_id: string
  evidence_type: string
  status: string
  content_hash: string
  captured_at: string
}
export type LotEvidenceItemContract = {
  id: string
  entity_id: string
  evidence_type: string
  status: string
  source: string
  reference: string
  metadata: Record<string, unknown>
  content_hash: string
  captured_at: string
}
export type LotEvidenceVerifyContract = {
  id: string
  entity_id: string
  status: string
  content_hash: string
}


/** Signed virtual telemetry receipt. This never authorizes operational ingestion. */
export type SignedTelemetryReceiptContract = {
  payload_sha256: string
  observation_id: string | null
  simulated: true
  status: "OBSERVATION_ONLY" | "TELEMETRY_ONLY"
}


/** Explicitly blocked settlement operations; no payment or settlement is created. */
export type SettlementOperationErrorContract = { detail: string }
