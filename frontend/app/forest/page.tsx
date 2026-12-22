"use client"

import { useState } from "react"
import {encryptDrafts,decryptDrafts,mergeDrafts,MAX_BACKUP_BYTES,type PendingObservation} from "./draft-backup"
import styles from "./workspace.module.css"
import EquipmentPanel, { type EquipmentWorkspace } from "./equipment"
import SpatialPanel, { validSpatial, type SpatialSnapshot } from "./spatial"
import PlanningPanel from "./planning"
import PreparednessPanel from "./preparedness"
import EcologyPanel from "./ecology"
import GatewayPanel,{validGateway,type GatewayWorkspace} from "./gateway"
import ReadinessPanel from "./readiness"
import SpecialistPanel from "./specialist"
import {lifecycleCsv} from "./lifecycle-export"
import {apiJson,apiPaths,getCapabilities} from "../../lib/aranya-api"
import type {DossierReceiptContract,ForestContextContract,ForestObservationQueueItem,ObservationHistoryContract,ObservationHistoryItem,ReviewedCandidatePage,DossierDraftRequest,DossierRequestReview,DossierReviewRequest,WildfireReviewRequest,LifecycleActionRequest} from "../../lib/aranya-contracts"

type Mode = "field" | "review" | "equipment" | "lifecycle"
type Context = ForestContextContract
type Dossier = DossierReceiptContract
type Observation = ForestObservationQueueItem
type CandidateHistory = ReviewedCandidatePage
type ManualObservation = ObservationHistoryItem
type ManualHistory = ObservationHistoryContract
type Session = { token: string; unit: string; mode: Mode }
const lifecycleStages:Record<string,string>={REVIEWED_CANDIDATE:"Reviewed candidate",INCIDENT_OPENED:"Incident opened",RESPONSE_ASSIGNED:"Response assigned",EXECUTION_DECLARED:"Execution declared",EXECUTION_INCOMPLETE:"Execution incomplete — closure blocked",CLOSED:"Independently closed",RECOVERY_ASSESSMENT_DECLARED:"Recovery assessment declared"}
const lifecycleActions:Record<string,string>={OPEN_INCIDENT:"Open synthetic incident",ASSIGN_RESPONSE:"Assign synthetic response",RECORD_EXECUTION:"Record synthetic execution",CLOSE_INCIDENT:"Independent closure",ASSESS_RECOVERY:"Specialist recovery assessment"}
type LifecycleRow={observation_id:string;kind:string;observed_at:string;stage:string;next_action:string|null;source_digest:string;execution_digest:string|null;assessment_kind:string|null}
type LifecycleSnapshot=Queue<LifecycleRow>&{unit_id:string;operational_incident:boolean;response_authorized:boolean;physical_activation_authorized:boolean;ecological_outcome_verified:boolean}

const nextActionForStage:Record<string,string>={REVIEWED_CANDIDATE:"OPEN_INCIDENT",INCIDENT_OPENED:"ASSIGN_RESPONSE",RESPONSE_ASSIGNED:"RECORD_EXECUTION",EXECUTION_DECLARED:"CLOSE_INCIDENT",CLOSED:"ASSESS_RECOVERY"}
const actionPaths:Record<string,string>={OPEN_INCIDENT:"open-synthetic-incident",ASSIGN_RESPONSE:"assign-synthetic-response",RECORD_EXECUTION:"record-synthetic-execution",CLOSE_INCIDENT:"close-synthetic-incident",ASSESS_RECOVERY:"assess-synthetic-recovery"}
const actionStatuses:Record<string,string>={OPEN_INCIDENT:"OPEN_SYNTHETIC",ASSIGN_RESPONSE:"ASSIGNED_SYNTHETIC",RECORD_EXECUTION:"EXECUTION_DECLARED_SYNTHETIC",CLOSE_INCIDENT:"CLOSED_SYNTHETIC",ASSESS_RECOVERY:"RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC"}
function LifecycleActionForm({row,busy,submit}:{row:LifecycleRow;busy:boolean;submit:(row:LifecycleRow,body:LifecycleActionRequest)=>Promise<void>}){
  const action=row.next_action
  const [note,setNote]=useState("")
  const [assignee,setAssignee]=useState("")
  const [kind,setKind]=useState("SYNTHETIC_FIELD_CHECK")
  const [outcome,setOutcome]=useState("EXERCISE_COMPLETED")
  const [assessment,setAssessment]=useState("BASELINE_REQUIRED")
  if(!action||nextActionForStage[row.stage]!==action)return null
  const executionBased=action==="CLOSE_INCIDENT"||action==="ASSESS_RECOVERY"
  const enabled=!busy&&note.trim().length>0&&(action!=="ASSIGN_RESPONSE"||assignee.trim().length>0)&&(!executionBased||!!row.execution_digest)
  function send(){
    if(!enabled)return
    const reason=note.trim()
    const source_digest=row.source_digest
    const execution_digest=row.execution_digest
    let body:LifecycleActionRequest
    switch(action){
      case "OPEN_INCIDENT":body={source_digest,reason};break
      case "ASSIGN_RESPONSE":body={source_digest,assigned_to:assignee.trim(),assignment_kind:kind,reason};break
      case "RECORD_EXECUTION":body={source_digest,outcome,note:reason};break
      case "CLOSE_INCIDENT":body={execution_digest,reason};break
      case "ASSESS_RECOVERY":body={execution_digest,assessment_kind:assessment,note:reason};break
      default:return
    }
    void submit(row,body)
  }
  return <form data-lifecycle-action={action} onSubmit={e=>{e.preventDefault();send()}}>
    {action==="ASSIGN_RESPONSE"&&<>
      <label>Assigned field officer identifier<input required maxLength={40} value={assignee} onChange={e=>setAssignee(e.target.value)} disabled={busy}/></label>
      <label>Synthetic assignment kind<select value={kind} onChange={e=>setKind(e.target.value)} disabled={busy}>
        <option value="SYNTHETIC_FIELD_CHECK">Field check</option><option value="SYNTHETIC_RESOURCE_REVIEW">Resource review</option><option value="SYNTHETIC_RECOVERY_REVIEW">Recovery review</option>
      </select></label>
      <p>Use an existing authorised field officer identifier. The API revalidates scope and eligibility.</p>
    </>}
    {action==="RECORD_EXECUTION"&&<label>Synthetic exercise outcome<select value={outcome} onChange={e=>setOutcome(e.target.value)} disabled={busy}><option value="EXERCISE_COMPLETED">Exercise completed</option><option value="EXERCISE_UNABLE_TO_COMPLETE">Unable to complete</option></select></label>}
    {action==="ASSESS_RECOVERY"&&<label>Recovery assessment requirement<select value={assessment} onChange={e=>setAssessment(e.target.value)} disabled={busy}><option value="BASELINE_REQUIRED">Baseline required</option><option value="MONITORING_PLAN_REQUIRED">Monitoring plan required</option><option value="SPECIALIST_REVIEW_REQUIRED">Specialist review required</option></select></label>}
    <label>{action==="RECORD_EXECUTION"||action==="ASSESS_RECOVERY"?"Synthetic assessment or execution note":"Reason for synthetic action"}<textarea required maxLength={1000} value={note} onChange={e=>setNote(e.target.value)} disabled={busy}/></label>
    <button type="submit" disabled={!enabled}>{lifecycleActions[action]}</button>
  </form>
}
function validLifecycle(data:LifecycleSnapshot,unit:string):boolean{
  return !!data&&data.unit_id===unit&&data.simulated===true&&data.operational_incident===false&&data.response_authorized===false&&data.physical_activation_authorized===false&&data.ecological_outcome_verified===false&&typeof data.has_more==="boolean"&&Array.isArray(data.items)&&data.items.length<=100&&data.items.every(r=>!!r&&typeof r.observation_id==="string"&&r.observation_id.length>0&&r.observation_id.length<=36&&["SMOKE","FLAME","HEAT"].includes(r.kind)&&typeof r.observed_at==="string"&&Object.prototype.hasOwnProperty.call(lifecycleStages,r.stage)&&(r.next_action===null||nextActionForStage[r.stage]===r.next_action)&&typeof r.source_digest==="string"&&/^[0-9a-f]{64}$/.test(r.source_digest)&&((r.next_action==="CLOSE_INCIDENT"||r.next_action==="ASSESS_RECOVERY")?(typeof r.execution_digest==="string"&&/^[0-9a-f]{64}$/.test(r.execution_digest)):r.execution_digest===null)&&(r.assessment_kind===null||["BASELINE_REQUIRED","MONITORING_PLAN_REQUIRED","SPECIALIST_REVIEW_REQUIRED"].includes(r.assessment_kind)))
}
type Queue<T> = { items: T[]; has_more: boolean; simulated: boolean }
type Equipment = { key_id: string; device: string; set_id: string; set_label: string; status: string; last_received_at: string | null; receipt_count: number }
type Continuity = { basis: string; visible_device_count: number; partial_scope: boolean; reception_counts: Record<string,number>; state: string; physical_health_verified: boolean; operational_readiness_verified: boolean }
type EquipmentSnapshot = Queue<Equipment> & { as_of: string; fresh_seconds: number; physical_health_verified: boolean; continuity: Continuity }

type Stakeholder = { group:string; participants:string; responsibilities:string[]; platformUse:string; boundary:string }
const stakeholders:Stakeholder[] = [
 {group:"State Forest Department leadership",participants:"PCCF / HoFF, APCCFs, Chief Conservator-level leadership and designated state nodal officers (titles and delegations to be confirmed against current MP orders).",responsibilities:["Set department policy, priorities, operating procedures and inter-division coordination.","Approve departmental programmes, budgets and authorised operating models through existing government processes.","Review statewide conservation, wildfire, readiness and compliance performance."],platformUse:"Statewide command views, policy dashboards, consolidated reports, escalation queues, programme oversight and audit trails.",boundary:"The platform supports decisions; it does not create statutory powers, issue government orders or replace the competent officer's approval."},
 {group:"Circle, division and reserve leadership",participants:"Conservator / Chief Conservator, Divisional Forest Officers, reserve directors and other notified territorial or protected-area heads.",responsibilities:["Manage delegated territorial and reserve operations within notified jurisdiction.","Allocate staff and resources, review range/beat submissions and coordinate incident preparedness.","Validate divisional records and escalate matters requiring higher or specialist authority."],platformUse:"Division and reserve dashboards, jurisdiction-scoped maps, incident summaries, resource plans, evidence dossiers and review workflows.",boundary:"Jurisdiction and delegation must come from authoritative government records; a user-selected unit or map layer is not proof of legal jurisdiction."},
 {group:"Sub-division, range and beat administration",participants:"Sub-Divisional Officers, Range Officers, Deputy Rangers, Foresters, Beat Officers and other notified field supervisors.",responsibilities:["Maintain operational unit hierarchy and assigned beat/range work plans.","Coordinate patrols, inspections, observations, local readiness and follow-up actions.","Review field submissions and assign tasks only within delegated powers."],platformUse:"Unit workspaces, assigned task queues, observation review, local asset registers, preparedness plans and escalation records.",boundary:"Unit hierarchy is an administrative scope, not a substitute for land-title, boundary or statutory-authority verification."},
 {group:"Frontline forest and wildlife field personnel",participants:"Forest guards, beat guards, foresters, patrol teams, wildlife watchers and authorised field staff.",responsibilities:["Submit time- and location-qualified observations and patrol/inspection records.","Record evidence provenance, safety constraints, field actions and follow-up status.","Report suspected wildfire, habitat, wildlife, encroachment or infrastructure concerns through approved channels."],platformUse:"Mobile/field forms, assigned work, evidence capture, offline draft handling, acknowledgement receipts and supervisor feedback.",boundary:"A submitted observation is not a verified incident, enforcement finding or permission to take coercive or hazardous action. Sensitive species, informant and location data require restricted handling."},
 {group:"Wildfire control room and incident coordination",participants:"Department control rooms, designated incident managers, fire-line coordinators and authorised response supervisors.",responsibilities:["Triage incoming alerts, correlate reports and maintain incident situational awareness.","Coordinate authorised departmental response, escalation, safety and inter-agency communications.","Record decisions, task ownership, handover and closure evidence."],platformUse:"Alert queues, geospatial context, incident timelines, resource status, communications logs and decision/evidence packets.",boundary:"Current ARANYA lifecycle surfaces are synthetic qualification workflows. No live dispatch, suppression command or incident authority is established."},
 {group:"Protected-area and biodiversity management",participants:"National park, sanctuary, tiger reserve and conservation landscape management teams; wildlife and habitat specialists.",responsibilities:["Monitor habitat pressures, wildlife-related risks, ecological restoration and protected-area operations.","Coordinate conservation plans, patrol priorities, mitigation and post-event monitoring.","Maintain provenance and sensitivity controls for ecological and wildlife records."],platformUse:"Protected-area views, habitat and restoration records, specialist assessments, monitoring plans and restricted ecological dossiers.",boundary:"Ecological outcomes, species findings and protected-area boundaries require qualified evidence and competent review; synthetic advisory outputs are not field findings."},
 {group:"GIS, remote sensing and technical intelligence",participants:"Department GIS cells, remote-sensing teams and authorised data providers such as FSI, ISRO/NRSC or other notified institutions where formally integrated.",responsibilities:["Maintain geospatial reference layers, metadata, coordinate systems and update lineage.","Assess satellite/remote-sensing products and communicate uncertainty, coverage and latency.","Support spatial analysis, map quality and data provenance."],platformUse:"Layer catalogue, map services, spatial assessments, imagery metadata, alert correlation and source-attributed analytical products.",boundary:"A provider name or imported fixture does not establish an official feed. CRS, licensing, source authenticity, validation and release authority must be recorded before operational reliance."},
 {group:"Equipment, ICT, telemetry and communications teams",participants:"Department IT cells, equipment custodians, telemetry administrators, network operators and authorised technical maintainers.",responsibilities:["Maintain asset identity, configuration, connectivity, maintenance and support records.","Administer approved device/gateway credentials with separation of registration, approval and revocation.","Manage cyber hygiene, service continuity, patching and technical incident response."],platformUse:"Asset and equipment registry, device/gateway lifecycle, diagnostics, maintenance schedules, service tickets and technical audit history.",boundary:"Credential or gateway receipts are not proof that physical equipment is installed, calibrated, powered, connected or operationally ready. Physical acceptance is separate."},
 {group:"Statutory, regulatory and law-enforcement authorities",participants:"Competent authorities under applicable forest, wildlife, environmental, land, disaster and criminal laws; designated magistrates, enforcement and police authorities where relevant.",responsibilities:["Exercise only powers conferred by applicable law and current delegation.","Issue, review or record statutory permissions, notices, enforcement actions and legally required determinations.","Provide authenticated orders or authoritative records when an approved integration exists."],platformUse:"Controlled statutory dossier exchange, reference to orders, due-date tracking, evidence chain and auditable decision records.",boundary:"ARANYA does not confer statutory authority or automate legal determinations. Each power, signatory, delegation, order and effective period must be independently verified."},
 {group:"District administration and disaster-management partners",participants:"District Collectors, district control rooms, SDMA/DDMA, fire and emergency services, SDRF/NDRF and other formally designated response partners.",responsibilities:["Coordinate multi-agency preparedness, public safety, logistics and incident support under applicable plans.","Exchange situation reports, resource requests, evacuation/safety information and after-action records.","Coordinate cross-boundary incidents through designated command structures."],platformUse:"Approved situation-report exchange, contact/escalation directory, resource coordination, incident handover and shared evidence packets.",boundary:"Inter-agency access is purpose-limited and requires formal agreements, identity assurance and data-sharing authority; platform access does not create command over another agency."},
 {group:"Local communities and community institutions",participants:"Forest-fringe residents, Gram Sabhas, Joint Forest Management Committees, Eco-Development Committees, community forest groups and recognised local institutions.",responsibilities:["Share local observations, traditional/community knowledge and concerns through agreed participation channels.","Participate in locally approved prevention, restoration, awareness and preparedness programmes.","Review relevant community programme records and provide feedback or grievances."],platformUse:"Accessible reporting and grievance channels, community programme updates, consultation records and consent-aware feedback.",boundary:"Participation must be inclusive and consent-aware. Community membership or a report does not imply legal title, statutory consent, land rights adjudication or authority to access restricted records."},
 {group:"Research, training and academic institutions",participants:"State Forest Research Institute (SFRI), universities, forestry/wildlife institutes, training academies and approved independent researchers.",responsibilities:["Conduct authorised research, ecological monitoring, training, evaluation and method development.","Document methods, uncertainty, ethics, sample provenance and review limitations.","Provide specialist advice without replacing departmental or statutory decisions."],platformUse:"Approved research datasets, training/simulation environments, methodology references, analytical reports and review comments.",boundary:"Research access requires ethics, permissions, licensing and data minimisation. Research outputs are advisory unless formally accepted by a competent authority."},
 {group:"Civil-society and conservation partners",participants:"Registered NGOs, conservation organisations, community-based organisations and programme implementation partners.",responsibilities:["Deliver approved conservation, restoration, awareness and community-support activities.","Submit programme milestones, field evidence and expenditure/output records under agreed terms.","Support independent feedback and grievance resolution."],platformUse:"Partner onboarding, scoped project workspaces, deliverable evidence, monitoring reports and agreement-linked review.",boundary:"Partner status does not grant government authority or unrestricted forest, wildlife, personal or geospatial data access. Agreements and role grants govern scope."},
 {group:"OEMs, vendors and service providers",participants:"Sensor and equipment OEMs, telecom/network providers, GIS/software suppliers, maintenance contractors and authorised integrators.",responsibilities:["Provide product specifications, warranty, maintenance, security advisories and service deliverables.","Support approved integration, installation, repair and service-level commitments.","Supply traceable bills, certificates and technical evidence for independent acceptance."],platformUse:"Controlled vendor catalogue, asset specifications, service tickets, warranty/maintenance evidence and integration records.",boundary:"Vendor declarations are not independent certification or proof of installation. Procurement, payment, commissioning and acceptance remain separate authorised processes."},
 {group:"Independent auditors, inspectors and verifiers",participants:"Departmental inspection teams, internal auditors, statutory auditors where applicable and independently appointed technical/ecological verifiers.",responsibilities:["Review evidence completeness, provenance, controls, decisions and compliance assertions.","Record findings, exceptions, corrective actions and independent verification statements.","Maintain independence and disclose conflicts of interest."],platformUse:"Read-only evidence rooms, immutable receipt references where supported, sampling queues, findings and corrective-action tracking.",boundary:"A platform-generated digest proves content identity only, not truth. Independence, competence, scope and statutory appointment require external evidence."},
 {group:"Finance, procurement, programme and funding stakeholders",participants:"Department finance/procurement units, treasury interfaces, approved programme authorities, CSR/funding partners and insurers where relevant.",responsibilities:["Manage budget approvals, procurement, contracts, grants, claims and financial controls through authorised systems.","Track programme outputs, asset lifecycle cost, maintenance liabilities and funding conditions.","Reconcile deliverables and expenditure with independently accepted evidence."],platformUse:"Budget and lifecycle planning, procurement dossier references, programme dashboards, contract milestones and audit-ready evidence exports.",boundary:"Planning estimates and generated BOQs are not sanctioned budgets, tenders, purchase orders, payment instructions or insurance determinations."},
 {group:"Citizens, complainants and public-information users",participants:"Citizens, visitors, affected persons, researchers and public-information requesters using approved public or grievance channels.",responsibilities:["Submit complaints, observations or information through lawful channels.","Seek public information and track responses where disclosure rules permit.","Provide feedback on service quality and conservation programmes."],platformUse:"Public information views, complaint intake, status tracking and disclosure workflows where separately authorised.",boundary:"Public access must be privacy-preserving and disclosure-reviewed. Sensitive patrol routes, wildlife locations, informants, credentials and personal data must not be exposed."},
 {group:"Central and cross-government data institutions",participants:"MoEFCC, FSI, National Tiger Conservation Authority and other central/state institutions only where a formal mandate, data agreement or approved interface applies.",responsibilities:["Publish authoritative policy, standards, datasets, advisories or reporting requirements within their remit.","Provide authenticated source data and update notices through approved channels.","Coordinate national reporting and inter-governmental programmes."],platformUse:"Versioned standards/reference library, source-attributed datasets, reporting exports and governed API integrations.",boundary:"Listing an institution does not imply endorsement, integration, data access or delegation. Each connection needs a verified endpoint, agreement, provenance and approval."}
]

const stakeholderAccessRows = [["State Forest Department leadership","Statewide policy and assigned portfolio; no blanket row access.","state_policy_read; programme_review; delegated_approval only by recorded order.","Government SSO, active named officer/posting, MFA; appointment and validity verified.","Policy author ≠ approver; budget/procurement/statutory sign-off stays with competent authority; dual control for privileged admin.","Confidential strategy, budget, personnel; wildlife/informant data restricted.","Officer, portfolio, delegation/order, decision, approvals, exports, access review."],["Circle, division and reserve leadership","Notified circle/division/reserve and subordinate units only.","territorial_read; divisional_review; delegated_task_assign.","Government identity, posting, current jurisdiction/delegation, MFA.","Submitter ≠ reviewer; cross-division override needs superior authority; no self-approval.","Operational plans, incidents, personnel; sensitive wildlife layers restricted.","Unit resolution, order ID, review, assignment, escalation, access log."],["Sub-division, range and beat administration","Assigned sub-division/range/beat and approved subordinate units.","range_read; field_review; task_assign within delegation.","Government identity, active posting, unit assignment, supervisor attestation.","Field submitter ≠ reviewer; assignment ≠ completion verification; out-of-scope escalated.","Patrol schedules, location, staff and incident evidence sensitive.","Submission, review, assignment, handover, edits, denials, escalation."],["Frontline forest and wildlife field personnel","Assigned beat, patrol, task; own submissions and expressly shared unit records.","observation_submit; assigned_task_update; evidence_upload to quarantine.","Managed department identity; device binding; step-up for sensitive actions; offline drafts revalidated on sync.","Cannot approve own observation, verify own evidence or close own incident workflow.","Precise wildlife locations, informants, personal data and field safety highly restricted.","Actor/device, time, location accuracy, digest, sync history, edits, supervisor decision."],["Wildfire control room and incident coordination","Authorised incident jurisdiction and assigned command scope; cross-unit only by incident assignment.","alert_triage; incident_coordinate; dispatch_recommend; incident_record.","Managed identity, shift roster, incident-role activation, MFA; command appointment verified.","Alert originator ≠ reviewer; assigner ≠ executor; closure/recovery independent; live command authority separately proven.","Live incidents, critical infrastructure, staff safety and sensitive location restricted.","Alert lineage, triage, role activation, communications, task events, approvals, closure."],["Protected-area and biodiversity management","Notified protected-area boundary and assigned management jurisdiction; species layers separately granted.","protected_area_read; biodiversity_record; specialist_review.","Government identity, posting, specialist credentials and area assignment where required.","Observer ≠ ecological verifier; independent specialist approval before sensitive release.","Critical habitat/species coordinates and anti-poaching data highly restricted.","Source/method, observer, uncertainty, specialist review, disclosure and access log."],["GIS, remote sensing and technical intelligence","Approved layer, project and geographic extent; provider data/licence scope.","geospatial_read; layer_steward; analysis_publish after validation.","Managed institutional or workload identity; signed source, licence, CRS and provenance.","Importer ≠ source validator ≠ publication approver; two-person operational layer release.","Sensitive coordinates, imagery, infrastructure and licensed datasets restricted.","Checksum, provider, acquisition time, CRS, licence, processing lineage, QA, release."],["Equipment, ICT, telemetry and communications teams","Assigned assets, sites, network segments and support windows; no general incident access.","asset_read; device_register; gateway_admin; credential_revoke; maintenance_update.","Managed identity, privileged MFA, device/workload certificates, key custody, time-bounded elevation.","Registrar ≠ approver; vendor ≠ installation acceptor; maintenance ≠ acceptance.","Credentials, keys, network topology, device locations and security logs highly restricted.","Credential lifecycle, key rotation, binding, admin elevation, config, diagnostics, revocation."],["Statutory, regulatory and law-enforcement authorities","Statutory subject, territory and case/mandate in authenticated lawful order.","statutory_dossier_read; order_reference_submit; determination only through approved legal workflow.","Verified government identity, appointment, statutory provision, delegation/order, case and validity; required signature/MFA.","Investigator ≠ adjudicator where required; applicant ≠ decision-maker; signatory authority verified per action.","Case, personal, enforcement, informant and evidence records highly confidential.","Order/delegation, legal basis, case ID, signatory, timestamps, evidence chain, disclosure."],["District administration and disaster-management partners","District/incident boundary and explicit inter-agency agreement; incident-specific least privilege.","interagency_sitrep_read; resource_request; incident_handover.","Government identity, agency affiliation, incident roster, federated trust/agreement, MFA.","Requesting agency ≠ accepting authority; each agency retains command; named acknowledgement.","Incident, public safety, infrastructure and personal data restricted by agreement.","Agency, agreement, incident scope, shared fields, acknowledgement, handover, expiry."],["Local communities and community institutions","Community/project/geographic programme scope; only consented or designated records.","community_report; programme_feedback; grievance_submit; public_status_read.","Proportionate verified/community account; assisted access; consent and representative mandate where relevant.","Reporter cannot adjudicate own grievance; committee representation validated; no restricted patrol/identity access.","Personal/grievance data confidential; traditional knowledge and sacred locations controlled.","Notice/consent, representative authority, receipt, redaction, routing, resolution."],["Research, training and academic institutions","Approved study area, dataset, duration and protocol; de-identified by default.","research_dataset_read; training_simulation; methodology_submit; advisory_comment.","Institutional identity, named researcher, ethics/permission, project ID, time-bound access.","Researcher ≠ data-release approver; advisor ≠ statutory decision-maker; sensitive outputs independently reviewed.","Personal, species, informant and cultural data restricted; minimised datasets.","Protocol, ethics/permit, data terms, extracts, transformations, retention, publication, revocation."],["Civil-society and conservation partners","Contract/grant/project deliverables and approved geography only.","partner_project_read; deliverable_submit; programme_update.","Verified organisation and representative, contract/grant, named users, sponsor approval.","Partner submits; department independently accepts; partner cannot certify own work or approve payment.","Beneficiary, community, financial and precise ecological data restricted.","Agreement, sponsor, user grant, provenance, review, acceptance, conflict, expiry."],["OEMs, vendors and service providers","Contracted assets, tickets, sites and support window only.","vendor_ticket_read; specification_submit; service_evidence_upload.","Verified entity/staff, contract, supplier identity and device certificate for machine access.","Vendor cannot approve procurement, commissioning, exception or own service acceptance.","Credentials, topology, security findings, staff/beneficiary and wildlife data excluded by default.","Contract, ticket, staff, remote session, component provenance, change and acceptance."],["Independent auditors, inspectors and verifiers","Read-only sampled scope and audit period; explicit case assignment.","audit_evidence_read; finding_submit; verification_attest.","Verified appointment/engagement, competence, organisation, conflict declaration, strong MFA.","Auditor independent of creator/implementer; reviewer cannot alter source; management response separate.","Audit records may include personal, enforcement and ecological data; redact by purpose.","Appointment, scope, sample, evidence refs, access/export, findings, response, sign-off."],["Finance, procurement, programme and funding stakeholders","Assigned scheme, budget head, contract, grant or asset cohort.","budget_read; estimate_prepare; procurement_dossier_read; milestone_review.","Government finance or verified funder identity; financial delegation, scheme and contract authority.","Estimator ≠ sanctioner; buyer ≠ receiver; receiver ≠ payment approver; vendor cannot approve invoice.","Financial, commercial, bank, beneficiary and contract data confidential.","Assumptions, budget head, sanction, tender/contract, receipt, invoice, acceptance, payment."],["Citizens, complainants and public-information users","Publicly released information and own complaint/request only.","public_read; complaint_submit; own_case_status; lawful RTI referral.","Anonymous public read where lawful; proportionate complaint identity; requester authority verified for protected records.","Complainant cannot decide grievance; disclosure officer independently reviews exemptions/redaction.","Personal and complaint content confidential; patrol, wildlife and security data withheld.","Notice, intake receipt, case access, redaction, disclosure decision, response, retention."],["Central and cross-government data institutions","Dataset/API agreement, statutory remit, purpose and geography; no implied reciprocal tenant access.","federated_dataset_read; official_reference_ingest; reporting_exchange.","Verified institutional/workload identity, signed credentials, allowlisted endpoint, agreement, provenance.","Source institution attests source; ARANYA steward validates; operational publication needs department approval.","Restricted personal, species, enforcement and infrastructure information may be present.","Agreement, endpoint, credential lifecycle, signature/hash, schema/version, lineage, use, revocation."]] as const

const statusLabels: Record<string, string> = { RECENT_RECEIPT: "Recent receipt", STALE_RECEIPT: "Stale receipt", NO_RECEIPTS: "No receipts", KEY_INACTIVE: "Key inactive", HISTORICAL_TIME_UNKNOWN: "Historical time unknown", TIME_UNKNOWN: "Time unknown" }
async function call<T>(session: Session, path: string, body?: object): Promise<T> {
  return apiJson<T>(path, { token: session.token, body })
}
function hasEngineering(payload:unknown):boolean {
  try {
    const value=typeof payload==="string"?JSON.parse(payload):payload
    return !!value&&typeof value==="object"&&value.engineering?.contract==="ARANYA-ASU-DESIGN/1"
  }catch{return false}
}
type DesignExport={contract:string;dossier_id:string;dossier_sha256:string;unit_id:string;simulated:boolean;physical_activation_authorized:boolean;procurement_authorized_inr:number;engineering:{result:{equipment:Record<string,unknown>[]}}}
function downloadExport(name:string,content:string,type:string){
  const url=URL.createObjectURL(new Blob([content],{type}))
  const a=document.createElement("a")
  a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function diagnosticsSummary(payload:unknown):string|null {
  try {
    const body=typeof payload==="string"?JSON.parse(payload):payload
    const d=body?.diagnostics
    if(!d)return null
    if(d.contract!=="ARANYA-ASU-DOSSIER-DIAGNOSTICS/1"||d.physical_units_tested!==0||d.actual_candidate_capture!==false||d.physical_activation_authorized!==false||!Array.isArray(d.candidate_links))return "Diagnostics unavailable; verify export."
    return d.candidate_links.length+" offline fixture(s) — 0 physical units tested"
  }catch{return "Diagnostics unavailable; verify export."}
}
function commissioningSummary(payload:unknown):string|null {
  try{
    const body=typeof payload==="string"?JSON.parse(payload):payload
    const c=body?.commissioning
    if(!c)return null
    if(c.contract!=="ARANYA-ASU-COMMISSIONING-DECLARATION/1"||c.status!=="HOLD_UNVERIFIED"||c.physical_assets_verified!==0||c.independent_acceptance_verified!==false||c.physical_activation_authorized!==false||c.procurement_authorized_inr!==0||!Array.isArray(c.assets))return "Commissioning record unavailable; verify export."
    return c.assets.length+" declared equipment instance(s) — 0 physical assets verified; HOLD"
  }catch{return "Commissioning record unavailable; verify export."}
}
function lifecycleSummary(payload:unknown):string|null {
  try {
    const body=typeof payload==="string"?JSON.parse(payload):payload
    const l=body?.lifecycle
    if(!l)return null
    if(l.contract!=="ARANYA-ASU-LIFECYCLE-PLAN/1"||l.status!=="HOLD_UNVERIFIED"||l.physical_assets_verified!==0||l.maintenance_completion_verified!==false||l.physical_activation_authorized!==false||!Array.isArray(l.candidate_plans))return "Lifecycle record unavailable; verify export."
    return l.candidate_plans.length+" candidate cohort(s) — lifecycle planning only; 0 physical assets verified"
  }catch{return "Lifecycle record unavailable; verify export."}
}
function qualificationSummary(payload:unknown):string|null {
  try {
    const body=typeof payload==="string"?JSON.parse(payload):payload
    const q=body?.qualification
    if(!q)return null
    if(q.contract!=="ARANYA-ASU-OEM-EVIDENCE/1"||q.qualification_status!=="HOLD_UNVERIFIED"||q.physical_activation_authorized!==false||q.procurement_authorized_inr!==0||!Array.isArray(q.declaration?.candidates))return "Qualification record unavailable; verify export."
    return q.declaration.candidates.length+" OEM candidate declaration(s) — HOLD_UNVERIFIED"
  }catch{return "Qualification record unavailable; verify export."}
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
  const [candidateHistory,setCandidateHistory]=useState<CandidateHistory|null>(null)
  const [incidentLifecycle,setIncidentLifecycle]=useState<LifecycleSnapshot|null>(null)
  const [manualHistory,setManualHistory]=useState<ManualHistory|null>(null)
  const [eventRef,setEventRef]=useState("")
  const [eventKind,setEventKind]=useState<PendingObservation["kind"]>("SMOKE")
  const [eventTime,setEventTime]=useState("")
  const [eventNote,setEventNote]=useState("")
  const [pendingManual,setPendingManual]=useState<PendingObservation[]>([])
  const [backupPass,setBackupPass]=useState("")
  const [backupFile,setBackupFile]=useState<File|null>(null)
  const [backupInputVersion,setBackupInputVersion]=useState(0)
  const [equipment, setEquipment] = useState<EquipmentSnapshot | null>(null)
  const [workspace, setWorkspace] = useState<EquipmentWorkspace | null>(null)
  const [gateways,setGateways]=useState<GatewayWorkspace|null>(null)
  const [workspaceVersion, setWorkspaceVersion] = useState(0)
  const [spatial, setSpatial] = useState<SpatialSnapshot | null>(null)
  const [advancedAvailable,setAdvancedAvailable]=useState(false)
  const [observationAvailable,setObservationAvailable]=useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  const [key, setKey] = useState("")
  const [site, setSite] = useState("VIRTUAL-DEMO")
  const [purpose, setPurpose] = useState("Synthetic wildfire bench")
  const [sets, setSets] = useState("1")
  const [reason, setReason] = useState("")
  const forestPath = (s: Session) => apiPaths.forest.unit(s.unit)

  async function refresh(s: Session) {
    setDossiers(null); setObservations(null); setManualHistory(null); setCandidateHistory(null); setIncidentLifecycle(null); setEquipment(null); setWorkspace(null); setGateways(null); setSpatial(null); setWorkspaceVersion(v=>v+1); setErrors([]);setAdvancedAvailable(false)
    let advancedRoutesAvailable=false
    let observationRoutesAvailable=false
    try{const capabilities=await getCapabilities();advancedRoutesAvailable=capabilities.features.forest_advanced_workspaces.available;observationRoutesAvailable=capabilities.features.forest_observations.available;setAdvancedAvailable(advancedRoutesAvailable);setObservationAvailable(observationRoutesAvailable)}
    catch{setErrors(["Backend capability discovery unavailable; no feature calls were attempted."]);return}
    if(s.mode==="lifecycle"){ 
      if(!advancedRoutesAvailable){setErrors(["Incident lifecycle is not registered in this backend runtime."]);return}
      try{
        const data=await call<LifecycleSnapshot>(s,apiPaths.forest.wildfireIncidentLifecycle(s.unit))
        if(!validLifecycle(data,s.unit))throw new Error("Unexpected lifecycle scope")
        setIncidentLifecycle(data)
      }catch{setErrors(e=>[...e,"Incident lifecycle unavailable or not granted."])}
      return
    }
    if(advancedRoutesAvailable){
    try {
      const data = await call<EquipmentSnapshot>(s, apiPaths.forest.deviceHealth(s.unit))
      if (data.simulated !== true || data.physical_health_verified !== false) throw new Error("Unexpected status mode")
      setEquipment(data)
    } catch { setErrors(e => [...e, "Equipment reception status unavailable or not granted."]) }
    try {
      const data = await call<EquipmentWorkspace>(s, apiPaths.forest.equipmentWorkspace(s.unit))
      if (data.simulated !== true || data.physical_activation_authorized !== false) throw new Error("Unexpected workspace mode")
      setWorkspace(data)
    } catch { setErrors(e => [...e, "Scoped equipment workspace unavailable or not granted."]) }
    try {
      const data = await call<SpatialSnapshot>(s, apiPaths.forest.spatialWorkspace(s.unit))
      if (!validSpatial(data,s.unit)) throw new Error("Unexpected spatial scope")
      setSpatial(data)
    } catch { setErrors(e => [...e, "Spatial workspace unavailable or not granted."]) }
    try {
      const data=await call<GatewayWorkspace>(s,apiPaths.forest.gatewayWorkspace(s.unit))
      if(!validGateway(data,s.unit))throw new Error("Unexpected gateway scope")
      setGateways(data)
    }catch{setErrors(e=>[...e,"Gateway workspace unavailable or not granted."])}
    }
    if (s.mode === "equipment") return
    if(!advancedRoutesAvailable&&s.mode==="review"){setErrors(e=>[...e,"Wildfire review routes are not registered in this backend runtime."]);return}
    if(advancedRoutesAvailable){
    const jobs = [call<Queue<Dossier>>(s, s.mode === "field" ? apiPaths.forest.dossiers(s.unit) : apiPaths.forest.dossierReview(s.unit))]
    const results = await Promise.allSettled(jobs)
    const dossierResult = results[0]
    if (dossierResult.status === "fulfilled" && dossierResult.value.simulated === true) setDossiers(dossierResult.value)
    else setErrors(e => [...e, "Dossier workspace unavailable or not granted."])
    }
    if (s.mode === "field" && observationRoutesAvailable) {
      try {
        const h=await call<ManualHistory>(s,apiPaths.forest.wildfireObservations(s.unit))
        if(h.unit_id!==s.unit||h.simulated!==true||h.operational_incident!==false||typeof h.draft_scope_sha256!=="string"||! /^[0-9a-f]{64}$/.test(h.draft_scope_sha256)||
          typeof h.has_more!=="boolean"||!Array.isArray(h.items)||h.items.length>100||
          !h.items.every(r=>typeof r.id==="string"&&typeof r.client_event_id==="string"&&
            ["SMOKE","FLAME","HEAT","OTHER"].includes(r.kind)&&typeof r.note==="string"&&
            typeof r.observed_at==="string"&&typeof r.received_at==="string"&&
            typeof r.payload_sha256==="string"&&/^[0-9a-f]{64}$/.test(r.payload_sha256)))
          throw new Error("Unexpected observation history")
        setManualHistory(h)
      }catch{setErrors(e=>[...e,"Manual observation workspace unavailable or not granted."])}
    } else if(s.mode==="field"){setErrors(e=>[...e,"Observation routes are not registered in this backend runtime."])}
    if (s.mode === "review") {
      try {
        const queue = await call<Queue<Observation>>(s, apiPaths.forest.wildfireReviewQueue(s.unit))
        if (queue.simulated !== true) throw new Error("Not simulated")
        setObservations(queue)
      } catch { setErrors(e => [...e, "Wildfire review workspace unavailable or not granted."]) }
      try{
        const h=await call<CandidateHistory>(s,apiPaths.forest.wildfireReviewedCandidates(s.unit))
        if(h.unit_id!==s.unit||h.simulated!==true||h.operational_incident!==false||h.response_authorized!==false||
          typeof h.has_more!=="boolean"||!Array.isArray(h.items)||h.items.length>100||
          !h.items.every(r=>typeof r.observation_id==="string"&&["SMOKE","FLAME","HEAT"].includes(r.kind)&&
            typeof r.observed_at==="string"&&typeof r.reviewed_at==="string"&&typeof r.reason==="string"&&
            typeof r.source_digest==="string"&&/^[0-9a-f]{64}$/.test(r.source_digest)&&r.status==="REVIEWED_SYNTHETIC_CANDIDATE"))
          throw new Error("Unexpected candidate handoff")
        setCandidateHistory(h)
      }catch{setErrors(e=>[...e,"Reviewed candidate handoff unavailable or not granted."])}
    }
  }
  async function connect() {
    setPendingManual([]); setBackupPass(""); setBackupFile(null); setBusy(true); setNotice(""); setErrors([]); setContext(null); setSession(null)
    const s: Session = { token: token.trim(), unit: unit.trim(), mode }
    try {
      const c = await call<Context>(s, apiPaths.forest.context(s.unit))
      if (c.id !== s.unit || typeof c.name !== "string" || typeof c.kind !== "string") throw new Error("Unexpected jurisdiction response")
      setContext(c); setSession(s); setToken(""); await refresh(s)
    } catch (e) { setErrors([e instanceof Error ? e.message : "Connection failed"]) }
    finally { setBusy(false) }
  }
  async function action(path: string, body: object, success: string) {
    if (!session || busy) return
    setBusy(true); setNotice(""); setErrors([])
    try {
      const receipt = await call<{simulated?: boolean; physical_activation_authorized?: boolean; operational_incident?: boolean}>(session, path, body)
      const wildfire = path.startsWith(apiPaths.forest.wildfireUnit(session.unit)+"/observations/")
      if (!receipt || receipt.simulated !== true || (wildfire ? receipt.operational_incident !== false : receipt.physical_activation_authorized !== false)) throw new Error("Unexpected mutation receipt; refresh and verify the recorded state")
      setReason("")
      await refresh(session)
      setNotice(success)
    }
    catch (e) { setErrors([e instanceof Error ? e.message : "Request failed"]) }
    finally { setBusy(false) }
  }
  async function lifecycleAction(row:LifecycleRow,body:LifecycleActionRequest){
    if(!session||busy||session.mode!=="lifecycle"||!incidentLifecycle||!row.next_action)return
    const action=row.next_action
    if(nextActionForStage[row.stage]!==action||!actionPaths[action]||!incidentLifecycle.items.some(r=>r===row))return
    setBusy(true);setNotice("");setErrors([])
    try{
      const receipt=await call<Record<string,unknown>>(session,apiPaths.forest.wildfireLifecycleAction(session.unit,row.observation_id,actionPaths[action]),body)
      if(!receipt||receipt.observation_id!==row.observation_id||receipt.unit_id!==session.unit||
        receipt.source_digest!==row.source_digest||receipt.status!==actionStatuses[action]||
        receipt.simulated!==true||receipt.operational_incident!==false||receipt.response_authorized!==false||
        receipt.physical_activation_authorized!==false)throw new Error("Unexpected lifecycle receipt; refresh to verify recorded state.")
      if(action==="RECORD_EXECUTION"&&(typeof receipt.execution_digest!=="string"||!/^[0-9a-f]{64}$/.test(receipt.execution_digest)||receipt.independently_verified!==false||receipt.closure_authorized!==false))throw new Error("Unexpected execution receipt.")
      if(action==="CLOSE_INCIDENT"&&(receipt.execution_digest!==row.execution_digest||receipt.execution_digest_verified!==true||receipt.actual_fire_extinguished!==false||receipt.recovery_verified!==false))throw new Error("Unexpected closure receipt.")
      if(action==="ASSESS_RECOVERY"&&(receipt.execution_digest!==row.execution_digest||receipt.recovery_verified!==false||receipt.ecological_outcome_verified!==false||receipt.actual_fire_extinguished!==false||typeof receipt.assessment_digest!=="string"||!/^[0-9a-f]{64}$/.test(receipt.assessment_digest)))throw new Error("Unexpected recovery receipt.")
      await refresh(session)
      setNotice("Synthetic action recorded. No operational authority granted.")
    }catch(e){setErrors([e instanceof Error?e.message:"Lifecycle action failed"]);await refresh(session);setErrors(e0=>[...e0,e instanceof Error?e.message:"Lifecycle action failed"])}
    finally{setBusy(false)}
  }
  function manualDraft():PendingObservation{
    if(!/^[A-Za-z0-9_.:-]{1,80}$/.test(eventRef)||eventRef.startsWith("signed:")||
      !["SMOKE","FLAME","HEAT","OTHER"].includes(eventKind)||eventNote.length>1000||
      eventTime.length>40||!/(Z|[+-][0-9]{2}:[0-9]{2})$/.test(eventTime)||!Number.isFinite(Date.parse(eventTime)))
      throw new Error("Enter a unique manual reference and a timestamp including timezone.")
    return {client_event_id:eventRef,kind:eventKind,observed_at:eventTime,note:eventNote,simulated:true}
  }
  function clearManual(){setEventRef("");setEventTime("");setEventNote("");setEventKind("SMOKE")}
  async function sendManual(s:Session,draft:PendingObservation){
    const receipt=await call<{id:string;client_event_id:string;kind:string;observed_at:string;payload_sha256:string;simulated:boolean;status:string}>(s,apiPaths.forest.wildfireObservations(s.unit),draft)
    if(receipt.simulated!==true||receipt.status!=="OBSERVATION_ONLY"||
      receipt.client_event_id!==draft.client_event_id||receipt.kind!==draft.kind||
      Date.parse(receipt.observed_at)!==Date.parse(draft.observed_at)||typeof receipt.id!=="string"||!receipt.id||
      typeof receipt.payload_sha256!=="string"||! /^[0-9a-f]{64}$/.test(receipt.payload_sha256))
      throw new Error("Unexpected observation receipt; keep reference and verify history.")
  }
  function queueManual(){
    if(!session||busy||session.mode!=="field"||!manualHistory)return
    setErrors([]);setNotice("")
    try{
      const draft=manualDraft()
      if(pendingManual.some(x=>x.client_event_id===draft.client_event_id)){
        const old=pendingManual.find(x=>x.client_event_id===draft.client_event_id)!
        if(JSON.stringify(old)!==JSON.stringify(draft))throw new Error("Queued reference conflicts with different content.")
      }else{
        if(pendingManual.length>=20)throw new Error("Session queue full; synchronize or explicitly discard a draft.")
        setPendingManual(old=>[...old,draft])
      }
      clearManual()
      setNotice("Synthetic draft held in this open session only; not submitted or verified.")
    }catch(e){setErrors([e instanceof Error?e.message:"Draft not queued"])}
  }
  async function submitManual(){
    if(!session||busy||session.mode!=="field"||!manualHistory)return
    setBusy(true);setNotice("");setErrors([])
    try{
      const draft=manualDraft()
      if(pendingManual.some(x=>x.client_event_id===draft.client_event_id))
        throw new Error("Reference is queued; use the queue retry to preserve exact content.")
      await sendManual(session,draft)
      clearManual()
      await refresh(session)
      setNotice("Synthetic observation receipt recorded; not a confirmed fire or operational incident.")
    }catch(e){setErrors([e instanceof Error?e.message:"Submission failed; retain reference and exact content for retry."])}
    finally{setBusy(false)}
  }
  function draftScope(h:ManualHistory,s:Session){
    if(h.unit_id!==s.unit||h.simulated!==true||h.operational_incident!==false||
      typeof h.draft_scope_sha256!=="string"||!/^[0-9a-f]{64}$/.test(h.draft_scope_sha256))throw new Error("Draft scope unavailable")
    return JSON.stringify([window.location.origin,new URL(api).origin,h.draft_scope_sha256])
  }
  async function backupManual(restore:boolean){
    if(!session||busy||session.mode!=="field"||!manualHistory)return
    setBusy(true);setErrors([]);setNotice("")
    try{
      if(restore){
        if(!backupFile||backupFile.size>MAX_BACKUP_BYTES)throw new Error("Choose a bounded encrypted backup file")
        // A fresh server response is mandatory before any draft is restored.
        const h=await call<ManualHistory>(session,apiPaths.forest.wildfireObservations(session.unit))
        if(draftScope(h,session)!==draftScope(manualHistory,session))throw new Error("Draft scope changed")
        const rows=await decryptDrafts(draftScope(h,session),await backupFile.text(),backupPass)
        // Recheck after potentially slow key derivation/decryption, before exposing drafts.
        const current=await call<ManualHistory>(session,apiPaths.forest.wildfireObservations(session.unit))
        if(draftScope(current,session)!==draftScope(h,session))throw new Error("Draft scope changed")
        setPendingManual(mergeDrafts(pendingManual,rows))
        setNotice("Encrypted drafts restored in this session. Review and retry individually; no automatic submission.")
      }else{
        const encrypted=await encryptDrafts(draftScope(manualHistory,session),pendingManual,backupPass)
        downloadExport("aranya-synthetic-drafts.json",encrypted,"application/json")
        setNotice("Encrypted backup prepared. Save the file and keep its separate passphrase; older copies may contain acknowledged drafts.")
      }
    }catch(e){setErrors([e instanceof Error?e.message:"Encrypted backup unavailable"])}
    finally{setBackupPass("");setBackupFile(null);setBackupInputVersion(v=>v+1);setBusy(false)}
  }
  async function retryManual(draft:PendingObservation){
    if(!session||busy||session.mode!=="field"||!pendingManual.includes(draft))return
    setBusy(true);setNotice("");setErrors([])
    try{
      await sendManual(session,draft)
      setPendingManual(old=>old.filter(x=>x!==draft))
      await refresh(session)
      setNotice("Queued synthetic observation acknowledged; not an operational incident.")
    }catch(e){setErrors([e instanceof Error?e.message:"Retry unavailable; draft retained."])}
    finally{setBusy(false)}
  }
  async function exportDesign(d:Dossier,format:"json"|"csv"|"lifecycle"){
    if(!session||busy)return
    setBusy(true);setErrors([])
    try{
      const area=session.mode==="review"?"dossier-review":"dossiers"
      const packet=await call<DesignExport>(session,apiPaths.forest.dossierExport(session.unit,area,d.id))
      if(packet.contract!=="ARANYA-ASU-DESIGN/1"||packet.dossier_id!==d.id||packet.dossier_sha256!==d.digest||packet.unit_id!==session.unit||packet.simulated!==true||packet.physical_activation_authorized!==false||packet.procurement_authorized_inr!==0)throw new Error("Unexpected export scope")
      const name="aranya-design-"+d.id.replace(/[^a-zA-Z0-9-]/g,"")
      if(format==="json")downloadExport(name+".json",JSON.stringify(packet,null,2),"application/json")
      else if(format==="lifecycle")downloadExport(name+"-lifecycle.csv",lifecycleCsv(packet),"text/csv;charset=utf-8")
      else{
        const columns=["function","quantity","existing_quantity","new_quantity","daily_load_wh","incremental_equipment_inr","annual_maintenance_inr"]
        const lines=packet.engineering.result.equipment.map(row=>columns.map(key=>{
          const val=row[key]
          if(val===null)return "UNKNOWN"
          if(key==="function"&&typeof val==="string"&&/^EQ(?:0[1-9]|1[0-4])$/.test(val))return val
          if(typeof val==="number"&&Number.isFinite(val)&&val>=0)return String(val)
          throw new Error("Invalid export field")
        }).join(","))
        downloadExport(name+".csv",["dossier_sha256,"+packet.dossier_sha256,"status,PLANNING_ONLY_NO_PROCUREMENT_AUTHORIZATION",columns.join(","),...lines].join("\r\n"),"text/csv;charset=utf-8")
      }
    }catch(e){setErrors([e instanceof Error?e.message:"Export denied or unavailable"])}
    finally{setBusy(false)}
  }
  function disconnect() {
    if(pendingManual.length&&!window.confirm("Discard all unsent session drafts and disconnect?"))return
    setPendingManual([]); setBackupPass(""); setBackupFile(null)
    setSession(null); setContext(null); setDossiers(null); setObservations(null); setManualHistory(null); setCandidateHistory(null); setIncidentLifecycle(null); setEquipment(null); setWorkspace(null); setGateways(null); setSpatial(null); setToken(""); setEventRef(""); setEventTime(""); setEventNote(""); setEventKind("SMOKE"); setReason(""); setKey(""); setSite("VIRTUAL-DEMO"); setPurpose("Synthetic wildfire bench"); setSets("1"); setErrors([]); setNotice(""); setWorkspaceVersion(v=>v+1); setBusy(false)
    // Replace the entire document and JS session; no scoped React subtree,
    // outstanding child request or history entry is used to reconnect.
    // This is local logout, not revocation of a separately issued bearer token.
    window.location.replace(window.location.pathname)
  }
  return <main className={styles.shell} data-session-state={session ? "connected" : "disconnected"}>
    <header className={styles.header}><div className={styles.headerTop}><div><p className={styles.eyebrow}>ARANYA / MADHYA PRADESH FOREST DEPARTMENT</p><h1>Forest Operations Centre</h1><p className={styles.headerSub}>A unified operational workspace for conservation, wildfire intelligence and evidence governance.</p></div><div className={styles.headerStatus}><span className={styles.statusDot}/> QUALIFICATION ENVIRONMENT</div></div><nav className={styles.topNav} aria-label="Primary workspace"><a href="#command-overview">Overview</a><a href="#readiness">Readiness</a><a href="#wildfire-workspace">Wildfire</a><a href="#equipment-workspace">Equipment</a><a href="#spatial-workspace">Spatial</a><a href="#dossier-workspace">Dossiers</a><a href="#stakeholder-directory">Stakeholders</a></nav><p className={styles.headerNotice}>Synthetic evidence only · No live field feed · Physical activation and statutory authority are not established</p><p><a href="/forest/administration" style={{color:"inherit"}}>Stakeholder identity administration (qualification)</a></p></header>
    <section id="stakeholder-directory" className={styles.stakeholderSection} aria-labelledby="stakeholder-title">
      <div className={styles.stakeholderHeading}>
        <div><p className={styles.contextLabel}>WHO ARANYA SERVES AND CONNECTS</p><h2 id="stakeholder-title">Stakeholder directory & responsibility map</h2></div>
        <span className={styles.stakeholderCount}>{stakeholders.length} stakeholder groups</span>
      </div>
      <p className={styles.stakeholderIntro}>A proposed, role-based ecosystem map for the Madhya Pradesh Forest Department operating model. It describes expected responsibilities and platform touchpoints—not a verified current organogram, named-person directory, statutory delegation, signed partnership or live integration. Final roles, titles, jurisdiction and access must be confirmed against current government orders and agreements.</p>
      <div className={styles.stakeholderGrid}>
        {stakeholders.map((item,index)=><article className={styles.stakeholderCard} key={item.group}>
          <div className={styles.stakeholderCardTop}><span className={styles.stakeholderIndex}>{String(index+1).padStart(2,"0")}</span><h3>{item.group}</h3></div>
          <p className={styles.stakeholderParticipants}>{item.participants}</p>
          <div className={styles.stakeholderBlock}><h4>Responsibilities</h4><ul>{item.responsibilities.map(line=><li key={line}>{line}</li>)}</ul></div>
          <div className={styles.stakeholderBlock}><h4>ARANYA platform touchpoints</h4><p>{item.platformUse}</p></div>
          <div className={styles.stakeholderBoundary}><strong>Authority & evidence boundary</strong><p>{item.boundary}</p></div>
        </article>)}
      </div>
      <div className={styles.accessMatrixHeading}>
        <div><p className={styles.contextLabel}>PROPOSED AUTHORIZATION MODEL — NOT CURRENTLY GRANTED</p><h3>Stakeholder-to-RBAC & data-access control matrix</h3></div>
      </div>
      <p className={styles.stakeholderIntro}>These are target access profiles, not deployed roles or live permissions. Grants must be tenant- and jurisdiction-scoped, purpose-limited, time-bounded where appropriate, deny-by-default and checked by the backend on every request and again in the write transaction. Browser-selected unit IDs and caller-controlled database settings are not authorization boundaries.</p>
      <div className={styles.accessMatrixWrap} role="region" aria-label="Stakeholder authorization and data access matrix" tabIndex={0}>
        <table className={styles.accessMatrix}>
          <thead><tr><th scope="col">Stakeholder</th><th scope="col">Jurisdiction / data scope</th><th scope="col">Proposed RBAC profile</th><th scope="col">Identity proof</th><th scope="col">Approval separation</th><th scope="col">Information sensitivity</th><th scope="col">Required audit evidence</th></tr></thead>
          <tbody>{stakeholderAccessRows.map((row,index)=><tr key={row[0]}><th scope="row"><span className={styles.matrixIndex}>{String(index+1).padStart(2,"0")}</span>{row[0]}</th>{row.slice(1).map((cell,col)=><td key={col}>{cell}</td>)}</tr>)}</tbody>
        </table>
      </div>
      <div className={styles.accessPrinciples}>
        <h3>Mandatory access-control rules</h3>
        <ul>
          <li><strong>Jurisdiction:</strong> derive scope from authoritative, effective-dated unit and boundary records; a browser-supplied unit ID is never proof of authority.</li>
          <li><strong>Delegation:</strong> retain legal/order reference, issuing authority, scope, effective dates, constraints and revocation for every delegated approval.</li>
          <li><strong>Identity:</strong> verify human/workload identity, active status, organisation, posting, role, unit grant and session/key validity; privileged actions require step-up authentication.</li>
          <li><strong>Separation of duties:</strong> enforce distinct actors for submission, review, approval, execution, acceptance and payment; prevent self-approval and record governed exceptions.</li>
          <li><strong>Information sensitivity:</strong> classify records and fields; apply least privilege, purpose limitation, redaction, retention, encryption and export controls, especially for wildlife locations, informants, personnel and credentials.</li>
          <li><strong>Audit:</strong> capture actor, verified identity, tenant/unit scope, purpose, source digest, delegation reference, action, before/after state, timestamp, approval chain and access/export events.</li>
          <li><strong>Enforcement boundary:</strong> this is a design target. Transaction-bound identity, DB role/RLS, direct-writer and append-only enforcement gaps remain; production grants stay blocked.</li>
        </ul>
      </div>
    </section>
    {!session ? <form key="disconnected" className={styles.panel} data-session-login="true" onSubmit={e => { e.preventDefault(); void connect() }}>
      <h2>Connect to authorised lab workspace</h2>
      <label>Unit identifier<input required maxLength={40} value={unit} onChange={e => setUnit(e.target.value)} disabled={busy}/></label>
      <label>Lab access token<input id="forest-lab-token" required type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} disabled={busy}/></label>
      <label>Workspace<select value={mode} onChange={e => setMode(e.target.value as Mode)} disabled={busy}><option value="field">Beat / field staff</option><option value="review">Independent reviewer</option><option value="equipment">Equipment status / IT</option><option value="lifecycle">Wildfire lifecycle</option></select></label>
      <p>Use an existing scoped test identity. No token is stored in browser storage. Access is checked by the API.</p>
      <button disabled={busy || !token.trim() || !unit.trim()}>{busy ? "Connecting…" : "Connect"}</button>
    </form> : <>
      <section className={styles.contextBar}><div><p className={styles.contextLabel}>AUTHORISED UNIT CONTEXT</p><h2>{context?.name}</h2><p>{context?.kind} · {context?.id} · {session.mode === "field" ? "Field operations" : session.mode === "equipment" ? "Equipment status" : session.mode==="lifecycle" ? "Wildfire lifecycle" : "Independent review"}</p></div><div className={styles.actions}><button disabled={busy} onClick={async () => { setBusy(true); try { await refresh(session) } finally { setBusy(false) } }}>↻ Refresh</button><button type="button" data-session-disconnect="true" disabled={busy} onClick={disconnect}>Disconnect</button></div></section><section id="command-overview" className={styles.commandPanel} aria-label="Command overview"><div className={styles.commandHeading}><div><p className={styles.contextLabel}>COMMAND OVERVIEW</p><h2>Unit intelligence at a glance</h2></div><span className={styles.simulationPill}>SIMULATED / QUALIFICATION</span></div><div className={styles.metricGrid}><article className={styles.metricCard}><span>Visible sensor credentials</span><strong>{equipment ? equipment.items.length + (equipment.has_more ? "+" : "") : "—"}</strong><small>{equipment ? "Authorised snapshot only" : "Unavailable / not granted"}</small></article><article className={styles.metricCard}><span>Visible equipment sets</span><strong>{workspace ? workspace.items.length + (workspace.has_more ? "+" : "") : "—"}</strong><small>Registry visibility, not installed inventory</small></article><article className={styles.metricCard}><span>Spatial records</span><strong>{spatial ? spatial.items.length + (spatial.has_more ? "+" : "") : "—"}</strong><small>Synthetic local-grid evidence only</small></article><article className={styles.metricCard}><span>Gateway sets</span><strong>{gateways ? gateways.items.length + (gateways.has_more ? "+" : "") : "—"}</strong><small>Virtual credential / receipt evidence</small></article></div><div className={styles.commandBottom}><div><strong>Production authorization</strong><span className={styles.holdPill}>HOLD</span></div><div><strong>Physical field readiness</strong><span className={styles.neutralPill}>Not verified</span></div><div><strong>Statutory authority</strong><span className={styles.neutralPill}>Not established</span></div></div><nav className={styles.workspaceLinks} aria-label="Workspace shortcuts"><a href="#readiness">Readiness overview <span>→</span></a><a href="#wildfire-workspace">Wildfire intelligence <span>→</span></a><a href="#equipment-workspace">Device & equipment <span>→</span></a><a href="#spatial-workspace">Spatial intelligence <span>→</span></a><a href="#dossier-workspace">Dossiers & compliance <span>→</span></a></nav></section>
      {session.mode==="lifecycle"?<section className={styles.panel} id="wildfire-workspace" data-incident-lifecycle="true"><h2>Synthetic wildfire lifecycle</h2>
        <p>Jurisdiction-scoped exercise records and separately authorised synthetic actions. No live dispatch, suppression or ecological outcome verified.</p>
        {incidentLifecycle?<><p>{incidentLifecycle.items.length}{incidentLifecycle.has_more?"+":""} scoped records shown</p>
          {incidentLifecycle.items.map(r=><article className={styles.record} key={r.observation_id} data-lifecycle-observation={r.observation_id}>
            <strong>{r.kind} — {lifecycleStages[r.stage]}</strong><p>Observed: {r.observed_at}</p>
            <p>Reference: <code>{r.observation_id}</code></p><p>Source digest: <code>{r.source_digest.slice(0,12)}…</code></p>
            {r.assessment_kind&&<p>Assessment requirement: {r.assessment_kind.replaceAll("_"," ").toLowerCase()}</p>}
            <p>Next eligible action: {r.next_action?lifecycleActions[r.next_action]:"None available to this actor"}</p>
            {r.next_action&&<LifecycleActionForm key={r.observation_id+":"+r.next_action} row={r} busy={busy} submit={lifecycleAction}/>}
          </article>)}</>:<p>Lifecycle unavailable. No zero-count assumption.</p>}
      </section>:<>
      {advancedAvailable?<div id="readiness"><ReadinessPanel unit={session.unit} equipment={equipment} inventory={workspace} gateways={gateways} spatial={spatial} dossiers={dossiers} mode={session.mode} busy={busy}/></div>:<section className={styles.panel}><h2>Advanced forest workspaces unavailable</h2><p>The backend has not registered the advanced development/test simulation route group. Device, gateway, spatial, dossier, planning and review actions are not offered in this runtime.</p></section>}
      {advancedAvailable&&<section id="equipment-workspace" className={styles.panel} aria-label="Synthetic equipment reception status">
        <h2>ASU equipment reception</h2>
        <p>Lab receipt activity only. No physical device health, connectivity or readiness is verified.</p>
        {equipment ? <>
          <p>Snapshot: {equipment.as_of} · Recent threshold: {equipment.fresh_seconds} seconds</p>
          <p>{equipment.items.length}{equipment.has_more ? "+" : ""} granted device records shown. Refresh for current status.</p>
          {equipment.continuity && <div className={styles.record} aria-label="ASU continuity summary">
            <strong>Operational continuity evidence</strong>
            <p>{equipment.continuity.visible_device_count} visible devices · {equipment.continuity.partial_scope ? "Partial results" : "Returned scope"}</p>
            <p>{equipment.continuity.reception_counts.RECENT_RECEIPT ?? 0} recent · {equipment.continuity.reception_counts.STALE_RECEIPT ?? 0} stale · {equipment.continuity.reception_counts.NO_RECEIPTS ?? 0} without receipts · {equipment.continuity.reception_counts.KEY_INACTIVE ?? 0} inactive keys</p>
            <p>Physical connectivity, power, battery charge, local queue depth and maintenance needs: not measured.</p>
            <p>Operational readiness: not verified.</p>
          </div>}
          {equipment.items.map(d => <article className={styles.record} key={d.key_id}>
            <strong>{d.set_label} ({d.set_id}) · {d.device}</strong>
            <p>{statusLabels[d.status] ?? "Unknown status"} · {d.receipt_count} signed receipts</p>
            <p>Last new receipt: {d.last_received_at ?? "Unknown"}</p>
          </article>)}
          {equipment.items.length === 0 && <p>No accessible device records. This does not establish absence of equipment.</p>}
        </> : <p>Equipment status unavailable. No health assumption.</p>}
      </section>}
      {advancedAvailable&&<div id="spatial-workspace"><SpatialPanel data={spatial}/></div>}
      {advancedAvailable&&session.mode === "review" && spatial && <SpecialistPanel key={`specialist-${workspaceVersion}`} unit={session.unit} items={spatial.items} busy={busy} historyRequest={(set,run)=>call(session,apiPaths.forest.asuSpatialTaskHistory(session.unit,set)+"?run="+encodeURIComponent(run))} request={(set,run)=>call(session,apiPaths.forest.asuSpatialAssessment(session.unit,set)+"?run="+encodeURIComponent(run))}/>}
      {advancedAvailable&&<div id="equipment-registry"><EquipmentPanel key={`equipment-${workspaceVersion}`} workspace={workspace} unit={session.unit} request={(path, body)=>call(session,path,body)} busy={busy} action={action}/></div>}
      {advancedAvailable&&<div id="gateway-workspace"><GatewayPanel key={`gateway-${workspaceVersion}`} data={gateways} unit={session.unit} busy={busy} action={action}/></div>}
      {advancedAvailable&&session.mode === "field" && dossiers && <PlanningPanel key={`planning-${workspaceVersion}`} unit={session.unit} request={body=>call(session,apiPaths.forest.siteDesign(session.unit),body)} save={body=>action(apiPaths.forest.dossiers(session.unit),body,"Engineering draft saved; no procurement approval")} busy={busy}/>}
      {advancedAvailable&&session.mode === "field" && dossiers && <PreparednessPanel key={`preparedness-${workspaceVersion}`} unit={session.unit} request={body=>call(session,apiPaths.forest.siteDesignPreparedness(session.unit),body)} busy={busy}/>}
      {advancedAvailable&&session.mode === "field" && dossiers && <EcologyPanel key={`ecology-${workspaceVersion}`} unit={session.unit} request={body=>call(session,apiPaths.forest.siteDesignEcology(session.unit),body)} busy={busy}/>}
      {session.mode !== "equipment" && <div id="dossier-workspace" className={styles.grid}>
      {advancedAvailable&&<section className={styles.panel}>
        <h2>{session.mode === "field" ? "Deployment dossiers" : "Deployment review queue"}</h2>
        {session.mode === "field" && dossiers && <form onSubmit={e => { e.preventDefault(); void action(apiPaths.forest.dossiers(session.unit),{request_key:key,virtual_site:site,purpose,virtual_sets:Number(sets)} satisfies DossierDraftRequest,"Virtual dossier saved") }}>
          <label>Unique request reference<input id="dossier-request" required maxLength={80} value={key} onChange={e=>setKey(e.target.value)} disabled={busy}/></label>
          <label>Virtual site<input id="dossier-site" required pattern={"VIRTUAL-[A-Za-z0-9_\\-]+"} maxLength={100} value={site} onChange={e=>setSite(e.target.value)} disabled={busy}/></label>
          <label>Purpose<textarea id="dossier-purpose" required maxLength={500} value={purpose} onChange={e=>setPurpose(e.target.value)} disabled={busy}/></label>
          <label>Virtual set count<input id="dossier-count" required type="number" min={0} max={100} step={1} value={sets} onChange={e=>setSets(e.target.value)} disabled={busy}/></label>
          <button disabled={busy}>Create virtual dossier</button>
        </form>}
        {dossiers ? <><p>{dossiers.items.length}{dossiers.has_more ? "+" : ""} records shown</p>{dossiers.items.map(d => <article className={styles.record} key={d.id} data-dossier-id={d.id}><strong>{dossierDetails(d.payload)}</strong>{qualificationSummary(d.payload)&&<p data-oem-summary="true">{qualificationSummary(d.payload)}</p>}{diagnosticsSummary(d.payload)&&<p data-oem-diagnostics="true">{diagnosticsSummary(d.payload)}</p>}{lifecycleSummary(d.payload)&&<p data-lifecycle-summary="true">{lifecycleSummary(d.payload)}</p>}{commissioningSummary(d.payload)&&<p data-commissioning-summary="true">{commissioningSummary(d.payload)}</p>}<p>Digest: <code>{d.digest.slice(0,12)}…</code></p>{hasEngineering(d.payload)&&<div className={styles.actions}><button disabled={busy} onClick={()=>void exportDesign(d,"json")}>Export verified design JSON</button><button disabled={busy} onClick={()=>void exportDesign(d,"csv")}>Export indicative BOQ CSV</button>{lifecycleSummary(d.payload)&&<button disabled={busy} onClick={()=>void exportDesign(d,"lifecycle")}>Export lifecycle planning CSV</button>}</div>}{session.mode === "field" ? (d.review_requested === true ? <p data-review-state="requested">Review requested — dossier remains draft.</p> : d.review_requested === false ? <button disabled={busy} onClick={()=>void action(apiPaths.forest.dossierRequestReview(session.unit,d.id),{digest:d.digest} satisfies DossierRequestReview,"Review requested; dossier remains draft")}>Request review</button> : <p data-review-state="unknown">Review status unavailable; refresh before acting.</p>) : <div className={styles.actions}>{(["READY_FOR_SYNTHETIC_ASSESSMENT","RETURN_FOR_CORRECTION"] as const).map(decision=><button key={decision} disabled={busy || !reason.trim()} onClick={()=>void action(apiPaths.forest.dossierReviewDecision(session.unit,d.id),{digest:d.digest,decision,reason} satisfies DossierReviewRequest,"Synthetic review recorded")}>{decision === "READY_FOR_SYNTHETIC_ASSESSMENT" ? "Ready for assessment" : "Return for correction"}</button>)}</div>}</article>)}</> : <p>Queue unavailable. No zero-count assumption.</p>}
      </section>}
      <section className={styles.panel} id="wildfire-workspace"><h2>{session.mode === "review" ? "Wildfire observation review" : "Virtual field-set integration"}</h2>
        {session.mode === "review" ? <><label>Reason for next review decision<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)} disabled={busy}/></label><p>Decisions apply only to injected synthetic signals.</p>{observations ? <><p>{observations.items.length}{observations.has_more ? "+" : ""} pending records shown</p>{observations.items.map(o=><article className={styles.record} key={o.id}><strong>{o.kind} — simulated</strong><p>{o.note}</p><p>{o.observed_at}</p><div className={styles.actions}>{(["SIMULATED_FIRE_SUPPORTED","DISMISSED"] as const).map(decision=><button key={decision} disabled={busy || !reason.trim()} onClick={()=>void action(apiPaths.forest.wildfireObservationReview(session.unit,o.id),{source_digest:o.payload_sha256,decision,reason} satisfies WildfireReviewRequest,"Observation review recorded; no operational incident")}>{decision === "DISMISSED" ? "Dismiss" : "Support synthetic signal"}</button>)}</div></article>)}</> : <p>Queue unavailable. No zero-count assumption.</p>}</> : <><h3>Manual synthetic observation</h3>
          <p>Training and software qualification only. Do not submit live incidents or sensitive locations.</p>
          {manualHistory ? <>
            <form data-manual-observation-form="true" onSubmit={e=>{e.preventDefault();void submitManual()}}>
              <label htmlFor="manual-observation-ref">Unique observation reference<input id="manual-observation-ref" required maxLength={80} value={eventRef} onChange={e=>setEventRef(e.target.value)} disabled={busy}/></label>
              <label htmlFor="manual-observation-kind">Signal type<select id="manual-observation-kind" value={eventKind} onChange={e=>setEventKind(e.target.value as PendingObservation["kind"])} disabled={busy}><option>SMOKE</option><option>FLAME</option><option>HEAT</option><option>OTHER</option></select></label>
              <label htmlFor="manual-observation-time">Observed time (ISO 8601 with timezone)<input id="manual-observation-time" required maxLength={40} placeholder="2026-12-04T17:00:00+05:30" value={eventTime} onChange={e=>setEventTime(e.target.value)} disabled={busy}/></label>
              <label htmlFor="manual-observation-note">Synthetic observation note<textarea id="manual-observation-note" maxLength={1000} value={eventNote} onChange={e=>setEventNote(e.target.value)} disabled={busy}/></label>
              <p>For retry after a lost response, reuse the exact reference, timestamp, signal and note.</p>
              <button disabled={busy}>Record synthetic observation</button>
              <button type="button" disabled={busy} onClick={queueManual}>Hold synthetic draft in session</button>
            </form>
            <h3>My manual receipts</h3>
            <p>{manualHistory.items.length}{manualHistory.has_more?"+":""} recent records shown; receipt does not mean independent review or incident confirmation.</p>
            {manualHistory.items.map(r=><article className={styles.record} key={r.id}><strong>{r.kind} — {r.client_event_id}</strong><p>Observed: {r.observed_at}</p><p>Received: {r.received_at}</p><p>{r.note}</p><p>Receipt digest: <code>{r.payload_sha256.slice(0,12)}…</code></p></article>)}
          </>:<p>Manual receipt history unavailable. No zero-count assumption; submission disabled.</p>}
          {session.mode==="field"&&<section aria-label="Session-only observation queue" className={styles.record}>
            <h3>Session-only observation queue</h3><p>Drafts remain in memory while this page stays open. Save an explicit encrypted backup before reload or disconnect. No automatic synchronization, offline login or live incident reporting.</p>
            <p>{pendingManual.length} of 20 draft slots used.</p>
            {pendingManual.map(d=><article key={d.client_event_id}><strong>{d.kind} — {d.client_event_id}</strong><p>{d.observed_at}</p><p>{d.note}</p><button type="button" disabled={busy||!observationAvailable} onClick={()=>void retryManual(d)}>Retry exact draft</button><button type="button" disabled={busy} onClick={()=>{if(window.confirm("Discard this unacknowledged synthetic draft?"))setPendingManual(old=>old.filter(x=>x!==d))}}>Discard draft</button></article>)}
            {manualHistory&&<div className={styles.record}>
              <h4>Encrypted synthetic draft backup</h4>
              <p>Choose a separate strong passphrase, not your access token or account password. The file can survive reload; restore requires fresh online authorization for the same scope and origin. Delete stale copies manually. Lost passphrases cannot be recovered.</p>
              <label>Backup passphrase<input type="password" autoComplete="new-password" minLength={12} maxLength={128} value={backupPass} onChange={e=>setBackupPass(e.target.value)} disabled={busy}/></label>
              <button type="button" disabled={busy||!pendingManual.length||backupPass.length<12} onClick={()=>void backupManual(false)}>Save encrypted drafts</button>
              <label>Encrypted draft file<input key={backupInputVersion} type="file" accept=".json,application/json" disabled={busy} onChange={e=>setBackupFile(e.target.files?.[0]??null)}/></label>
              <button type="button" disabled={busy||!backupFile||backupPass.length<12} onClick={()=>void backupManual(true)}>Restore encrypted drafts</button>
            </div>}
          </section>}
          <h3>Virtual field-set integration</h3><p>Camera, environmental sensor and weather fixtures send signed frames through the local ASU virtual edge client.</p><p>Device credentials are provisioned outside the browser. This workspace does not claim live device health or generate sensor data.</p><code>python -m app.virtual_edge --help</code></>}
      </section>
      {session.mode==="review"&&advancedAvailable&&<section className={styles.panel} data-reviewed-candidates="true"><h2>My reviewed synthetic candidates</h2>
        <p>Read-only handoff evidence. No operational incident, dispatch, response or closure authorized.</p>
        {candidateHistory?<><p>{candidateHistory.items.length}{candidateHistory.has_more?"+":""} records shown</p>
          {candidateHistory.items.map(r=><article className={styles.record} key={r.observation_id} data-reviewed-observation={r.observation_id}>
            <strong>{r.kind} — reviewed synthetic candidate</strong><p>Observed: {r.observed_at}</p><p>Reviewed: {r.reviewed_at}</p><p>{r.reason}</p>
            <p>Source digest: <code>{r.source_digest.slice(0,12)}…</code></p></article>)}</>:<p>Candidate handoff unavailable. No zero-count assumption.</p>}
      </section>}
      </div>}
      </>}
    </>}
    <div aria-live="polite" className={styles.messages}>{busy && <p>Processing request…</p>}{notice && <p>{notice}</p>}{errors.map((e,i)=><p key={i}>{e}</p>)}</div>
  </main>
}
