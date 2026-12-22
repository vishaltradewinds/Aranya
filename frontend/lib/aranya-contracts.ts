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
  journey: { key: string; next_action: string; questions: string[] }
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
