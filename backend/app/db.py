from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy import create_engine, String, DateTime, Float, JSON, ForeignKey, Boolean, CheckConstraint, false, LargeBinary
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
import os
from .runtime_config import load_runtime
RUNTIME = load_runtime(os.environ)
DATABASE_URL = RUNTIME.database_url
engine_kwargs={}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"]={"check_same_thread":False}
else:
    engine_kwargs["pool_pre_ping"]=True
engine=create_engine(DATABASE_URL,**engine_kwargs)
SessionLocal=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
class Base(DeclarativeBase): pass
class LotRecord(Base):
    __tablename__="lots"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    producer_id:Mapped[str]=mapped_column(String(100),nullable=False,index=True)
    product:Mapped[str]=mapped_column(String(200),nullable=False)
    species:Mapped[str|None]=mapped_column(String(200))
    quantity_kg:Mapped[float]=mapped_column(Float,nullable=False)
    origin_state:Mapped[str]=mapped_column(String(100),nullable=False,index=True)
    origin_district:Mapped[str]=mapped_column(String(100),nullable=False,index=True)
    source_type:Mapped[str]=mapped_column(String(100),nullable=False)
    evidence_status:Mapped[str]=mapped_column(String(50),nullable=False)
    regulatory_status:Mapped[str]=mapped_column(String(50),nullable=False)
    status:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class AuditRecord(Base):
    __tablename__="audit_events"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    entity_id:Mapped[str]=mapped_column(String(40),nullable=False,index=True)
    action:Mapped[str]=mapped_column(String(100),nullable=False)
    actor:Mapped[str]=mapped_column(String(100),nullable=False)
    data:Mapped[dict]=mapped_column(JSON,nullable=False)
    occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class OrganizationRecord(Base):
    __tablename__="organizations"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    name:Mapped[str]=mapped_column(String(200),nullable=False)
    org_type:Mapped[str]=mapped_column(String(80),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class UserRecord(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    organization_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False,index=True)
    name:Mapped[str]=mapped_column(String(200),nullable=False)
    role:Mapped[str]=mapped_column(String(50),nullable=False)
    active:Mapped[bool]=mapped_column(Boolean,default=True,nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class LotTransitionRecord(Base):
    __tablename__="lot_transitions"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    lot_id:Mapped[str]=mapped_column(ForeignKey("lots.id"),nullable=False,index=True)
    from_status:Mapped[str]=mapped_column(String(50),nullable=False)
    to_status:Mapped[str]=mapped_column(String(50),nullable=False)
    actor:Mapped[str]=mapped_column(String(100),nullable=False)
    reason:Mapped[str]=mapped_column(String(500),nullable=False)
    occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class EvidenceRecord(Base):
    __tablename__="evidence"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    entity_id:Mapped[str]=mapped_column(String(40),nullable=False,index=True)
    evidence_type:Mapped[str]=mapped_column(String(50),nullable=False)
    status:Mapped[str]=mapped_column(String(50),nullable=False)
    source:Mapped[str]=mapped_column(String(200),nullable=False)
    reference:Mapped[str]=mapped_column(String(500),nullable=False)
    metadata_json:Mapped[dict]=mapped_column(JSON,nullable=False)
    content_hash:Mapped[str]=mapped_column(String(64),nullable=False)
    captured_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class NetworkRecord(Base):
    __tablename__="networks"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    organization_id:Mapped[str|None]=mapped_column(ForeignKey("organizations.id"),nullable=True,index=True)
    name:Mapped[str]=mapped_column(String(200),nullable=False)
    network_type:Mapped[str]=mapped_column(String(80),nullable=False,index=True)
    description:Mapped[str|None]=mapped_column(String(1000))
    capabilities:Mapped[list]=mapped_column(JSON,nullable=False,default=list)
    needs:Mapped[list]=mapped_column(JSON,nullable=False,default=list)
    jurisdiction:Mapped[str|None]=mapped_column(String(200))
    active:Mapped[bool]=mapped_column(Boolean,default=True,nullable=False,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class NetworkLinkRecord(Base):
    __tablename__="network_links"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    source_network_id:Mapped[str]=mapped_column(ForeignKey("networks.id"),nullable=False,index=True)
    target_network_id:Mapped[str]=mapped_column(ForeignKey("networks.id"),nullable=False,index=True)
    relation:Mapped[str]=mapped_column(String(80),nullable=False)
    status:Mapped[str]=mapped_column(String(40),nullable=False)
    evidence_id:Mapped[str|None]=mapped_column(String(40))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)


class JourneyRecord(Base):
    __tablename__="journeys"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    stakeholder_id:Mapped[str]=mapped_column(String(100),nullable=False,index=True)
    intent_type:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    journey_key:Mapped[str]=mapped_column(String(100),nullable=False,index=True)
    state:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    intent_payload:Mapped[dict]=mapped_column(JSON,nullable=False)
    next_action:Mapped[str]=mapped_column(String(200),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)


class WorkTaskRecord(Base):
    __tablename__="work_tasks"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    journey_id:Mapped[str]=mapped_column(ForeignKey("journeys.id"),nullable=False,index=True)
    network_id:Mapped[str|None]=mapped_column(ForeignKey("networks.id"),nullable=True,index=True)
    assigned_to:Mapped[str|None]=mapped_column(String(100),nullable=True,index=True)
    task_type:Mapped[str]=mapped_column(String(80),nullable=False,index=True)
    title:Mapped[str]=mapped_column(String(200),nullable=False)
    state:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    quantity:Mapped[float|None]=mapped_column(Float)
    unit:Mapped[str|None]=mapped_column(String(30))
    location:Mapped[str|None]=mapped_column(String(200))
    due_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    evidence_required:Mapped[list]=mapped_column(JSON,nullable=False,default=list)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class WorkOutcomeRecord(Base):
    __tablename__="work_outcomes"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False,index=True)
    outcome_type:Mapped[str]=mapped_column(String(80),nullable=False)
    state:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    evidence_id:Mapped[str|None]=mapped_column(String(40))
    notes:Mapped[str|None]=mapped_column(String(1000))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)


class HandoverRecord(Base):
    __tablename__="handovers"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False,index=True)
    from_party:Mapped[str]=mapped_column(String(100),nullable=False)
    to_party:Mapped[str]=mapped_column(String(100),nullable=False)
    quantity:Mapped[float|None]=mapped_column(Float)
    unit:Mapped[str|None]=mapped_column(String(30))
    evidence_id:Mapped[str|None]=mapped_column(String(40))
    state:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    accepted_by:Mapped[str|None]=mapped_column(String(100))
    accepted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    notes:Mapped[str|None]=mapped_column(String(1000))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
class SettlementRecord(Base):
    __tablename__="settlements"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False,index=True)
    outcome_id:Mapped[str|None]=mapped_column(ForeignKey("work_outcomes.id"),nullable=True,index=True)
    payer:Mapped[str]=mapped_column(String(100),nullable=False)
    payee:Mapped[str]=mapped_column(String(100),nullable=False)
    amount:Mapped[float]=mapped_column(Float,nullable=False)
    currency:Mapped[str]=mapped_column(String(10),nullable=False,default="INR")
    basis:Mapped[str]=mapped_column(String(500),nullable=False)
    state:Mapped[str]=mapped_column(String(50),nullable=False,index=True)
    reference:Mapped[str|None]=mapped_column(String(200))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)


class EvidenceObjectRecord(Base):
    __tablename__="evidence_objects"
    id:Mapped[str]=mapped_column(String(40),primary_key=True)
    entity_id:Mapped[str]=mapped_column(String(40),nullable=False,index=True)
    evidence_type:Mapped[str]=mapped_column(String(50),nullable=False)
    object_uri:Mapped[str]=mapped_column(String(1000),nullable=False)
    content_hash:Mapped[str]=mapped_column(String(64),nullable=False,index=True)
    mime_type:Mapped[str|None]=mapped_column(String(100))
    size_bytes:Mapped[int|None]=mapped_column()
    captured_by:Mapped[str]=mapped_column(String(100),nullable=False)
    captured_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    storage_status:Mapped[str]=mapped_column(String(40),nullable=False)

class CommercialLotScope(Base):
    __tablename__="commercial_lot_scope"
    lot_id:Mapped[str]=mapped_column(ForeignKey("lots.id"),primary_key=True)
    organization_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class CommercialLotReviewGrant(Base):
    __tablename__="commercial_lot_review_grants"
    __table_args__=(CheckConstraint("length(authority_ref) BETWEEN 1 AND 500",name="ck_lot_review_authority_ref"),)
    lot_id:Mapped[str]=mapped_column(ForeignKey("commercial_lot_scope.lot_id"),primary_key=True)
    reviewer_id:Mapped[str]=mapped_column(ForeignKey("users.id"),primary_key=True)
    reviewer_org_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    active:Mapped[bool]=mapped_column(Boolean,nullable=False,server_default=false())
    authority_ref:Mapped[str]=mapped_column(String(500),nullable=False)

class CommercialJourneyScope(Base):
    __tablename__="commercial_journey_scope"
    journey_id:Mapped[str]=mapped_column(ForeignKey("journeys.id"),primary_key=True)
    organization_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class CommercialHandoverScope(Base):
    __tablename__="commercial_handover_scope"
    __table_args__=(CheckConstraint("sender_id<>recipient_id",name="ck_handover_distinct_parties"),)
    handover_id:Mapped[str]=mapped_column(ForeignKey("handovers.id"),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False,unique=True)
    journey_id:Mapped[str]=mapped_column(ForeignKey("commercial_journey_scope.journey_id"),nullable=False)
    organization_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    sender_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    recipient_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class CommercialTaskEvidence(Base):
    __tablename__="commercial_task_evidence"
    __table_args__=(CheckConstraint("length(content_hash)=64 AND length(payload) BETWEEN 1 AND 1048576",name="ck_task_evidence_payload"),)
    evidence_id:Mapped[str]=mapped_column(ForeignKey("evidence_objects.id"),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False)
    organization_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    evidence_type:Mapped[str]=mapped_column(String(50),nullable=False)
    content_hash:Mapped[str]=mapped_column(String(64),nullable=False)
    payload:Mapped[bytes]=mapped_column(LargeBinary,nullable=False)

class CommercialTaskReviewGrant(Base):
    __tablename__="commercial_task_review_grants"
    __table_args__=(CheckConstraint("length(authority_ref) BETWEEN 1 AND 500",name="ck_task_review_authority"),)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),primary_key=True)
    reviewer_id:Mapped[str]=mapped_column(ForeignKey("users.id"),primary_key=True)
    reviewer_org_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    active:Mapped[bool]=mapped_column(Boolean,nullable=False,server_default=false())
    authority_ref:Mapped[str]=mapped_column(String(500),nullable=False)

class CommercialOutcomeReview(Base):
    __tablename__="commercial_outcome_reviews"
    __table_args__=(CheckConstraint("length(content_hash)=64 AND length(outcome_digest)=64 AND length(note) BETWEEN 1 AND 1000",name="ck_outcome_review_digest"),)
    outcome_id:Mapped[str]=mapped_column(ForeignKey("work_outcomes.id"),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False)
    evidence_id:Mapped[str]=mapped_column(ForeignKey("commercial_task_evidence.evidence_id"),nullable=False)
    reviewer_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    reviewer_org_id:Mapped[str]=mapped_column(ForeignKey("organizations.id"),nullable=False)
    authority_ref:Mapped[str]=mapped_column(String(500),nullable=False)
    content_hash:Mapped[str]=mapped_column(String(64),nullable=False)
    outcome_digest:Mapped[str]=mapped_column(String(64),nullable=False)
    note:Mapped[str]=mapped_column(String(1000),nullable=False)
    recorded_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class CommercialOutcomeManifest(Base):
    __tablename__="commercial_outcome_manifests"
    __table_args__=(CheckConstraint("length(manifest_digest)=64",name="ck_outcome_manifest_digest"),)
    outcome_id:Mapped[str]=mapped_column(ForeignKey("work_outcomes.id"),primary_key=True)
    task_id:Mapped[str]=mapped_column(ForeignKey("work_tasks.id"),nullable=False)
    manifest:Mapped[dict]=mapped_column(JSON,nullable=False)
    manifest_digest:Mapped[str]=mapped_column(String(64),nullable=False)

class CommercialHandoverPacket(Base):
    __tablename__="commercial_handover_packets"
    __table_args__=(CheckConstraint("length(packet_digest)=64",name="ck_handover_packet_digest"),)
    handover_id:Mapped[str]=mapped_column(ForeignKey("commercial_handover_scope.handover_id"),primary_key=True)
    packet:Mapped[dict]=mapped_column(JSON,nullable=False)
    packet_digest:Mapped[str]=mapped_column(String(64),nullable=False)

class CommercialHandoverAcknowledgement(Base):
    __tablename__="commercial_handover_acknowledgements"
    __table_args__=(CheckConstraint("length(packet_digest)=64",name="ck_handover_ack_digest"),)
    handover_id:Mapped[str]=mapped_column(ForeignKey("commercial_handover_packets.handover_id"),primary_key=True)
    recipient_id:Mapped[str]=mapped_column(ForeignKey("users.id"),nullable=False)
    packet_digest:Mapped[str]=mapped_column(String(64),nullable=False)
    note:Mapped[str|None]=mapped_column(String(1000),nullable=True)
    recorded_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

def _register_identity_tables(m):
    # Current ORM catalog; frozen revision 0029 remains independent.
    def table(name, *columns):
        return sa.Table('commercial_identity_' + name, m, *columns)
    def uid(name, **kw):
        return sa.Column(name, sa.String(40), sa.ForeignKey('users.id'), **kw)
    def org():
        return sa.Column('organization_id', sa.String(40), sa.ForeignKey('organizations.id'), nullable=False)
    def ref():
        return sa.Column('authority_ref', sa.String(500), nullable=False)
    def ts(name, **kw):
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, **kw)
    def digest(name):
        return sa.Column(name, sa.String(64), nullable=False)
    def req(**kw):
        return sa.Column('request_id', sa.String(40), sa.ForeignKey('commercial_identity_requests.id'), **kw)
    table('epochs', uid('user_id', primary_key=True), sa.Column('epoch', sa.BigInteger, nullable=False),
          sa.CheckConstraint('epoch >= 0 AND epoch <= 2147483647', name='ck_ci_epoch_range'))
    table('authorities', sa.Column('id', sa.String(40), primary_key=True), uid('user_id', nullable=False), org(), ref(),
          sa.Column('scope', sa.String(40), nullable=False), ts('valid_from'), ts('valid_until'),
          sa.Column('active', sa.Boolean, nullable=False, server_default=sa.false()),
          sa.CheckConstraint("scope IN ('INVITE','ACTIVATE','REVOKE') AND valid_until > valid_from AND length(authority_ref) BETWEEN 1 AND 500", name='ck_ci_authority_scope'),
          sa.UniqueConstraint('user_id','organization_id','scope','authority_ref',name='uq_ci_authority'))
    table('requests', sa.Column('id', sa.String(40), primary_key=True), org(), uid('initiator_id', nullable=False),
          sa.Column('target_id', sa.String(40), nullable=False), sa.Column('action', sa.String(16), nullable=False),
          sa.Column('target_role', sa.String(50), nullable=True), sa.Column('expected_epoch', sa.BigInteger, nullable=True),
          sa.Column('identity_binding', sa.String(64), nullable=True), ref(), digest('request_digest'),
          ts('created_at'), ts('expires_at'),
          sa.UniqueConstraint('id','request_digest',name='uq_ci_request_digest'),
          sa.CheckConstraint("target_id <> initiator_id AND length(request_digest)=64 AND expires_at>created_at AND length(authority_ref) BETWEEN 1 AND 500",name='ck_ci_request_binding'),
          sa.CheckConstraint("(action='INVITE' AND expected_epoch IS NULL AND identity_binding IS NOT NULL AND length(identity_binding)=64 AND target_role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH') AND target_role IS NOT NULL) OR (action IN ('ACTIVATE','REVOKE') AND expected_epoch IS NOT NULL AND expected_epoch>=0 AND expected_epoch<2147483647 AND target_role IS NULL AND identity_binding IS NULL)", name='ck_ci_request_action'))
    table('approvals', req(primary_key=True), uid('approver_id', nullable=False), digest('request_digest'), ts('approved_at'),
          sa.ForeignKeyConstraint(['request_id','request_digest'],['commercial_identity_requests.id','commercial_identity_requests.request_digest'],name='fk_ci_approval_digest'))
    table('execution_receipts', req(primary_key=True), uid('target_id', nullable=False), digest('request_digest'), digest('result_digest'),
          sa.Column('before_epoch', sa.BigInteger, nullable=True), sa.Column('after_epoch', sa.BigInteger, nullable=False), ts('executed_at'),
          sa.ForeignKeyConstraint(['request_id','request_digest'],['commercial_identity_requests.id','commercial_identity_requests.request_digest'],name='fk_ci_receipt_digest'),
          sa.ForeignKeyConstraint(['request_id'],['commercial_identity_approvals.request_id'],name='fk_ci_receipt_approval'),
          sa.CheckConstraint('length(result_digest)=64 AND after_epoch BETWEEN 0 AND 2147483647 AND ((before_epoch IS NULL AND after_epoch=0) OR (before_epoch IS NOT NULL AND before_epoch>=0 AND after_epoch=before_epoch+1))',name='ck_ci_receipt_epoch'))
    table('bindings', uid('user_id', primary_key=True), digest('binding'), req(nullable=False), ts('bound_at'),
          sa.UniqueConstraint('binding',name='uq_ci_binding'), sa.UniqueConstraint('request_id',name='uq_ci_binding_request'),
          sa.CheckConstraint('length(binding)=64',name='ck_ci_binding_length'))
    table('enrollment_proofs', req(primary_key=True), digest('binding'), sa.Column('provider_reference',sa.String(500),nullable=False),
          ts('verified_at'), ts('valid_until'), sa.Column('revoked',sa.Boolean,nullable=False,server_default=sa.false()),
          sa.CheckConstraint('length(binding)=64 AND length(provider_reference) BETWEEN 1 AND 500 AND valid_until>verified_at',name='ck_ci_proof'))

_register_identity_tables(Base.metadata)

class CommercialIdentityEpoch(Base):
    __table__ = Base.metadata.tables["commercial_identity_epochs"]

class CommercialIdentityAuthority(Base):
    __table__ = Base.metadata.tables["commercial_identity_authorities"]

class CommercialIdentityRequest(Base):
    __table__ = Base.metadata.tables["commercial_identity_requests"]

class CommercialIdentityApproval(Base):
    __table__ = Base.metadata.tables["commercial_identity_approvals"]

class CommercialIdentityExecutionReceipt(Base):
    __table__ = Base.metadata.tables["commercial_identity_execution_receipts"]

class CommercialIdentityBinding(Base):
    __table__ = Base.metadata.tables["commercial_identity_bindings"]

class CommercialIdentityEnrollmentProof(Base):
    __table__ = Base.metadata.tables["commercial_identity_enrollment_proofs"]

def _register_review_grant_tables(m):
    def table(name,*columns):return sa.Table('commercial_review_grant_'+name,m,*columns)
    def uid(name,**kw):return sa.Column(name,sa.String(40),sa.ForeignKey("users.id"),**kw)
    def org(name):return sa.Column(name,sa.String(40),sa.ForeignKey("organizations.id"),nullable=False)
    def task():return sa.Column("task_id",sa.String(40),sa.ForeignKey("work_tasks.id"),nullable=False)
    def digest(name):return sa.Column(name,sa.String(64),nullable=False)
    def stamp(name):return sa.Column(name,sa.DateTime(timezone=True),nullable=False)
    def ref():return sa.Column("authority_ref",sa.String(500),nullable=False)
    def req(**kw):return sa.Column("request_id",sa.String(40),sa.ForeignKey('commercial_review_grant_'+"requests.id"),**kw)
    table("authorities",sa.Column("id",sa.String(40),primary_key=True),
        uid("actor_id",nullable=False),org("organization_id"),task(),sa.Column("action",sa.String(16),nullable=False),
        ref(),stamp("valid_from"),stamp("valid_until"),sa.Column("active",sa.Boolean,nullable=False,server_default=sa.false()),
        sa.CheckConstraint("action IN ('ISSUE','REVOKE') AND valid_until>valid_from AND length(trim(authority_ref)) BETWEEN 1 AND 500",name="ck_crg_authority"),
        sa.UniqueConstraint("actor_id","organization_id","task_id","action","authority_ref",name="uq_crg_authority"))
    table("requests",sa.Column("id",sa.String(40),primary_key=True),task(),org("task_org"),
        uid("reviewer_id",nullable=False),org("reviewer_org"),uid("initiator_id",nullable=False),
        sa.Column("action",sa.String(16),nullable=False),sa.Column("expected_version",sa.BigInteger,nullable=False),
        digest("expected_grant_digest"),ref(),stamp("created_at"),stamp("expires_at"),digest("request_digest"),
        sa.CheckConstraint("task_org<>reviewer_org AND initiator_id<>reviewer_id AND action IN ('ISSUE','REVOKE') AND expected_version BETWEEN 0 AND 2147483646 AND expires_at>created_at AND length(trim(authority_ref)) BETWEEN 1 AND 500 AND length(request_digest)=64 AND length(expected_grant_digest)=64",name="ck_crg_request"),
        sa.CheckConstraint("action<>'REVOKE' OR expected_version>0",name="ck_crg_revoke_version"),
        sa.UniqueConstraint("id","request_digest","reviewer_org","initiator_id","reviewer_id",name="uq_crg_approval_binding"),
        sa.UniqueConstraint("id","request_digest","task_id","reviewer_id","expected_version","expected_grant_digest",name="uq_crg_receipt_binding"))
    table("approvals",req(primary_key=True),digest("request_digest"),org("reviewer_org"),
        uid("initiator_id",nullable=False),uid("reviewer_id",nullable=False),uid("approver_id",nullable=False),stamp("approved_at"),
        sa.CheckConstraint("approver_id<>initiator_id AND approver_id<>reviewer_id",name="ck_crg_independent_approval"),
        sa.ForeignKeyConstraint(["request_id","request_digest","reviewer_org","initiator_id","reviewer_id"],
            ['commercial_review_grant_'+"requests."+c for c in ("id","request_digest","reviewer_org","initiator_id","reviewer_id")],name="fk_crg_exact_approval"),
        sa.UniqueConstraint("request_id","request_digest",name="uq_crg_approved_digest"))
    table("receipts",req(primary_key=True),digest("request_digest"),task(),uid("reviewer_id",nullable=False),
        sa.Column("before_version",sa.BigInteger,nullable=False),digest("before_digest"),
        sa.Column("after_version",sa.BigInteger,nullable=False),digest("after_digest"),stamp("executed_at"),
        sa.CheckConstraint("before_version BETWEEN 0 AND 2147483646 AND after_version=before_version+1 AND length(before_digest)=64 AND length(after_digest)=64",name="ck_crg_receipt_step"),
        sa.ForeignKeyConstraint(["request_id","request_digest","task_id","reviewer_id","before_version","before_digest"],
            ['commercial_review_grant_'+"requests."+c for c in ("id","request_digest","task_id","reviewer_id","expected_version","expected_grant_digest")],name="fk_crg_exact_receipt"),
        sa.ForeignKeyConstraint(["request_id","request_digest"],['commercial_review_grant_'+"approvals.request_id",'commercial_review_grant_'+"approvals.request_digest"],name="fk_crg_receipt_approval"),
        sa.UniqueConstraint("task_id","reviewer_id","after_version",name="uq_crg_single_version"),
        sa.UniqueConstraint("request_id","task_id","reviewer_id","after_version","after_digest",name="uq_crg_version_binding"))
    table("versions",sa.Column("task_id",sa.String(40),primary_key=True),sa.Column("reviewer_id",sa.String(40),primary_key=True),
        sa.Column("version",sa.BigInteger,nullable=False),digest("grant_digest"),sa.Column("last_request_id",sa.String(40),nullable=False),
        sa.ForeignKeyConstraint(["task_id","reviewer_id"],["commercial_task_review_grants.task_id","commercial_task_review_grants.reviewer_id"],name="fk_crg_canonical_grant"),
        sa.ForeignKeyConstraint(["last_request_id","task_id","reviewer_id","version","grant_digest"],
            ['commercial_review_grant_'+"receipts."+c for c in ("request_id","task_id","reviewer_id","after_version","after_digest")],name="fk_crg_current_receipt"),
        sa.CheckConstraint("version BETWEEN 1 AND 2147483647 AND length(grant_digest)=64",name="ck_crg_version"))

_register_review_grant_tables(Base.metadata)

# Canonical documentary linkage, with additive parent indexes.
def _register_documentary_grant_links(m):
    for name, parent, columns in (
        ("uq_crg_review_binding","commercial_outcome_reviews",("outcome_id","task_id","reviewer_id","authority_ref")),
        ("uq_crg_issue_binding","commercial_review_grant_requests",("id","action","authority_ref")),
    ):
        sa.Index(name,*(m.tables[parent].c[col] for col in columns),unique=True)
    sa.Table("commercial_review_grant_documentary_links",m,
        sa.Column("outcome_id",sa.String(40),primary_key=True),
        sa.Column("task_id",sa.String(40),nullable=False),
        sa.Column("reviewer_id",sa.String(40),nullable=False),
        sa.Column("authority_ref",sa.String(500),nullable=False),
        sa.Column("request_id",sa.String(40),nullable=False),
        sa.Column("grant_action",sa.String(16),nullable=False,server_default="ISSUE"),
        sa.Column("grant_version",sa.BigInteger,nullable=False),
        sa.Column("grant_digest",sa.String(64),nullable=False),
        sa.CheckConstraint("grant_action='ISSUE' AND grant_version BETWEEN 1 AND 2147483647 AND length(grant_digest)=64",name="ck_crg_documentary_issue"),
        sa.ForeignKeyConstraint(["outcome_id","task_id","reviewer_id","authority_ref"],
            ["commercial_outcome_reviews."+x for x in ("outcome_id","task_id","reviewer_id","authority_ref")],name="fk_crg_documentary_review"),
        sa.ForeignKeyConstraint(["request_id","grant_action","authority_ref"],
            ["commercial_review_grant_requests."+x for x in ("id","action","authority_ref")],name="fk_crg_documentary_issue"),
        sa.ForeignKeyConstraint(["request_id","task_id","reviewer_id","grant_version","grant_digest"],
            ["commercial_review_grant_receipts."+x for x in ("request_id","task_id","reviewer_id","after_version","after_digest")],name="fk_crg_documentary_receipt"))

_register_documentary_grant_links(Base.metadata)

# Canonical forest identity metadata; managed migrations own DDL and triggers.
from .forest_identity_schema_candidate import candidate_metadata as _forest_identity_metadata
_forest_identity_metadata(Base.metadata)
from .forest_identity_consent_metadata import consent_metadata as _forest_consent_metadata
_forest_consent_metadata(Base.metadata)

def init_db():
    # Local development may bootstrap SQLite. Production databases are migration-managed.
    if RUNTIME.requires_migrations:
        return
    if not DATABASE_URL.startswith("sqlite") and not RUNTIME.allow_create_all:
        return
    Base.metadata.create_all(engine)