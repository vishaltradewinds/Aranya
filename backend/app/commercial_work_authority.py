"""Explicit workflow scope and actual-party authority; no global administrator bypass."""
from fastapi import HTTPException
from sqlalchemy import select
from .auth import Principal, Role, FOREST_ROLES, allowed
from .db import (JourneyRecord, CommercialJourneyScope, WorkTaskRecord,
                 CommercialHandoverScope, HandoverRecord, UserRecord)
from .commercial_identity import assert_current_commercial_identity

def lock_query(db, query, model, write):
    if write and db.bind.dialect.name=='postgresql':
        return query.with_for_update(of=model)
    return query

def scoped_journey(db, journey_id, principal, *, write=False):
    assert_current_commercial_identity(db.connection(),principal,lock=write)
    q=select(JourneyRecord,CommercialJourneyScope).join(
        CommercialJourneyScope,CommercialJourneyScope.journey_id==JourneyRecord.id
    ).where(JourneyRecord.id==journey_id,
        CommercialJourneyScope.owner_id==principal.user_id,
        CommercialJourneyScope.organization_id==principal.organization_id,
        JourneyRecord.stakeholder_id==CommercialJourneyScope.owner_id)
    row=db.execute(lock_query(db,q,JourneyRecord,write)).one_or_none()
    if row is None:
        raise HTTPException(404,"Journey not found")
    return row[0]

def scoped_task(db, task_id, principal, *, write=False):
    assert_current_commercial_identity(db.connection(),principal,lock=write)
    q=select(WorkTaskRecord).join(JourneyRecord,JourneyRecord.id==WorkTaskRecord.journey_id).join(
        CommercialJourneyScope,CommercialJourneyScope.journey_id==JourneyRecord.id
    ).where(WorkTaskRecord.id==task_id,
        CommercialJourneyScope.owner_id==principal.user_id,
        CommercialJourneyScope.organization_id==principal.organization_id,
        JourneyRecord.stakeholder_id==CommercialJourneyScope.owner_id)
    task=db.execute(lock_query(db,q,WorkTaskRecord,write)).scalar_one_or_none()
    if task is None:
        raise HTTPException(404,"Task not found")
    return task

def active_party(db,user_id,org,permission):
    user=db.get(UserRecord,user_id)
    if user is None or user.organization_id!=org or not user.active:
        raise HTTPException(404,"Authorized counterparty not found")
    try:
        role=Role(user.role)
    except ValueError:
        raise HTTPException(404,"Authorized counterparty not found") from None
    party=Principal(user_id,org,role)
    if role in FOREST_ROLES or not allowed(party,permission):
        raise HTTPException(404,"Authorized counterparty not found")
    assert_current_commercial_identity(db.connection(),party,lock=True)
    return party

def recipient_handover(db,handover_id,principal):
    assert_current_commercial_identity(db.connection(),principal,lock=True)
    binding=db.get(CommercialHandoverScope,handover_id)
    if (binding is None or binding.recipient_id!=principal.user_id
        or binding.organization_id!=principal.organization_id):
        raise HTTPException(404,"Handover not found")
    # Lock parent task first, then the receipt, matching proposal lock order.
    sender=active_party(db,binding.sender_id,binding.organization_id,"transaction:handover")
    task=scoped_task(db,binding.task_id,sender,write=True)
    h=db.execute(lock_query(db,select(HandoverRecord).where(
        HandoverRecord.id==handover_id),HandoverRecord,True)).scalar_one_or_none()
    if (h is None or h.task_id!=task.id or task.journey_id!=binding.journey_id
        or h.from_party!=binding.sender_id or h.to_party!=binding.recipient_id):
        raise HTTPException(404,"Handover not found")
    return h,task
