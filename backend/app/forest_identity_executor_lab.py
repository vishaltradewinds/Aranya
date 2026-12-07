"""Unmounted, fixture-only PostgreSQL lifecycle executor.

Caller owns the outer disposable transaction. No API, issuer, authority
bootstrap, real identity verification, production privileges or deployment.
"""
from hashlib import sha256
import json
import sqlalchemy as sa
from .forest_identity_lifecycle import Action, Request, Approval, Delegation, Target, Proof, plan, valid_id, valid_digest
from .auth import Role
from .db import Base, RUNTIME
from .db_security_probe import identity

ORG="synthetic-fi-org"
PREFIX="synthetic-fi-"


def execute(connection, request_id):
    c=connection
    if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and c.dialect.name=="postgresql" and c.in_transaction()):
        raise RuntimeError("Disposable integrated PostgreSQL transaction required")
    identity(c)
    if not valid_id(request_id) or not request_id.startswith(PREFIX):
        raise ValueError("Fixture request required")
    def table(name):
        return Base.metadata.tables[name]
    def fi(name):
        return table("forest_identity_"+name)
    def one(t, predicate):
        row=c.execute(sa.select(t).where(predicate).with_for_update()).mappings().one_or_none()
        if row is None: raise ValueError("Current forest lifecycle record required")
        return row
    def optional(t,predicate):
        return c.execute(sa.select(t).where(predicate).with_for_update()).mappings().one_or_none()
    def write(stmt):
        # psycopg/SQLAlchemy may report -1 for INSERT rowcount. Require one
        # actual RETURNING row, not a driver-specific rowcount heuristic.
        rows=c.execute(stmt.returning(sa.literal(1))).all()
        if len(rows)!=1: raise ValueError("Lifecycle transaction conflict")

    with c.begin_nested():
        # Serialize this synthetic organization, then lock current users and
        # authorities in canonical order. No row outside this fixture scope.
        o=table("organizations")
        org=one(o,o.c.id==ORG)
        if org["org_type"]!="FOREST_DEPARTMENT": raise ValueError("Wrong fixture domain")
        q=fi("requests")
        row=one(q,sa.and_(q.c.id==request_id,q.c.organization_id==ORG))
        request=Request(row["id"],row["organization_id"],row["target_id"],Role(row["target_role"]),
            row["initiator_id"],row["initiator_authority_id"],Action(row["action"]),
            row["expected_epoch"],row["binding_sha256"],row["created_at"],row["expires_at"])
        if request.digest()!=row["request_digest"]: raise ValueError("Request digest mismatch")
        a=fi("approvals")
        approval_row=one(a,a.c.request_id==request_id)
        approval=Approval(approval_row["approver_id"],approval_row["authority_id"],
                          approval_row["request_digest"],approval_row["approved_at"])
        ids=sorted({request.target_id,request.initiator_id,approval.approver_id})
        if len(ids)!=3 or any(not x.startswith(PREFIX) for x in ids):
            raise ValueError("Synthetic distinct actors required")
        u=table("users")
        actors={x:one(u,sa.and_(u.c.id==x,u.c.organization_id==ORG)) for x in ids}
        d=fi("authorities")
        auths={x:one(d,sa.and_(d.c.id==x,d.c.organization_id==ORG)) for x in
               sorted({request.initiator_authority_id,approval.authority_id})}
        def delegation(key):
            v=auths[key]; actor=actors.get(v["actor_id"])
            if actor is None or not valid_digest(v["delegation_evidence_sha256"]):
                raise ValueError("Delegation evidence missing")
            return Delegation(v["actor_id"],v["organization_id"],Role(actor["role"]),v["id"],
                Action(v["action"]),Role(v["target_role"]),v["function"],v["valid_from"],
                v["valid_until"],v["active"],actor["active"],org["org_type"])
        receipts=fi("receipts")
        if optional(receipts,receipts.c.request_id==request_id) is not None:
            raise ValueError("Already executed; historical receipt preserved")
        epochs=fi("epochs"); bindings=fi("bindings")
        epoch=optional(epochs,epochs.c.user_id==request.target_id)
        binding=optional(bindings,bindings.c.user_id==request.target_id)
        current=actors[request.target_id]
        highest=c.execute(sa.select(sa.func.max(receipts.c.after_epoch)).where(
            receipts.c.target_id==request.target_id)).scalar_one()
        if (epoch is None)!=(binding is None) or (epoch is None and highest is not None):
            raise ValueError("Incomplete identity history")
        if epoch is not None and (highest!=epoch["epoch"] or epoch["binding_sha256"]!=binding["binding_sha256"]):
            raise ValueError("Noncurrent identity history")
        target=Target(current["id"],current["organization_id"],org["org_type"],Role(current["role"]),
            current["active"],None if epoch is None else epoch["epoch"],
            None if binding is None else binding["binding_sha256"])
        proof=None
        if request.action is not Action.REVOKE:
            t=fi("proofs"); v=one(t,t.c.request_id==request_id)
            if not valid_digest(v["provider_evidence_sha256"]): raise ValueError("Proof evidence missing")
            proof=Proof(v["user_id"],ORG,v["binding_sha256"],v["verified_at"],v["valid_until"],v["revoked"])
        # Database wall clock after acquiring the locks (not transaction start).
        now=c.execute(sa.text("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint")).scalar_one()
        result=plan(request,approval,delegation(request.initiator_authority_id),
                    delegation(approval.authority_id),target,proof,now=now,synthetic=True)
        digest=sha256(json.dumps(result,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
        write(receipts.insert().values(request_id=request_id,target_id=target.user_id,action=request.action.value,
            request_digest=request.digest(),result_digest=digest,before_epoch=target.epoch,
            after_epoch=result["next_epoch"],executed_at=now))
        if epoch is None:
            write(bindings.insert().values(user_id=target.user_id,binding_sha256=request.binding_sha256,
                  request_id=request_id,action="ENROLL",bound_at=now))
            write(epochs.insert().values(user_id=target.user_id,epoch=0,last_request_id=request_id,
                  binding_sha256=request.binding_sha256))
        else:
            write(epochs.update().where(sa.and_(epochs.c.user_id==target.user_id,epochs.c.epoch==target.epoch,
                  epochs.c.last_request_id==epoch["last_request_id"])).values(epoch=result["next_epoch"],last_request_id=request_id))
        write(u.update().where(sa.and_(u.c.id==target.user_id,u.c.organization_id==ORG,
              u.c.role==target.role.value,u.c.active==target.active)).values(active=result["active"]))
        return dict(result,fixture_mutation_recorded=True,production_authorized=False,result_digest=digest)
