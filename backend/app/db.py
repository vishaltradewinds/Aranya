from datetime import datetime, timezone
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

def init_db():
    # Local development may bootstrap SQLite. Production databases are migration-managed.
    if RUNTIME.requires_migrations:
        return
    if not DATABASE_URL.startswith("sqlite") and not RUNTIME.allow_create_all:
        return
    Base.metadata.create_all(engine)