"""Object scope is explicit; no inferred legacy ownership or ADMIN bypass."""
from fastapi import HTTPException
from sqlalchemy import select
from .db import LotRecord, CommercialLotScope, CommercialLotReviewGrant
from .commercial_identity import assert_current_commercial_identity

def scoped_lot(db, lot_id, principal, *, review=False, write=False):
    assert_current_commercial_identity(db.connection(),principal,lock=write)
    query=select(LotRecord,CommercialLotScope).join(
        CommercialLotScope,CommercialLotScope.lot_id==LotRecord.id
    ).where(LotRecord.id==lot_id)
    if write and db.bind.dialect.name=='postgresql':
        query=query.with_for_update(of=LotRecord)
    row=db.execute(query).one_or_none()
    if row is None:
        raise HTTPException(404,"Lot not found")
    lot,scope=row
    if lot.producer_id!=scope.owner_id:
        raise HTTPException(404,"Lot not found")
    if not review:
        if scope.owner_id!=principal.user_id or scope.organization_id!=principal.organization_id:
            raise HTTPException(404,"Lot not found")
        return lot
    # Independent reviewer, explicitly assigned to this lot and current organization.
    if (principal.role.value!='COMPLIANCE' or scope.owner_id==principal.user_id
        or scope.organization_id==principal.organization_id):
        raise HTTPException(404,"Lot not found")
    grant_query=select(CommercialLotReviewGrant).where(
        CommercialLotReviewGrant.lot_id==lot_id,
        CommercialLotReviewGrant.reviewer_id==principal.user_id,
        CommercialLotReviewGrant.reviewer_org_id==principal.organization_id,
        CommercialLotReviewGrant.active.is_(True),
    )
    if write and db.bind.dialect.name=='postgresql':
        grant_query=grant_query.with_for_update(read=True)
    grant=db.execute(grant_query).scalar_one_or_none()
    if grant is None or not grant.authority_ref.strip():
        raise HTTPException(404,"Lot not found")
    return lot
