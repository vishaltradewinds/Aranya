"""Bounded authenticated lifecycle execution candidate, disposable owner transaction only.

Require exact recorded authorization sessions and current canonical identity,
proof, delegation and request linkage before invoking the existing executor.
No production route, bootstrap, generic write privileges or independent signature
over the request. This is not a database-enforced replacement for the lab owner.
"""
from hashlib import sha256
import jwt
import sqlalchemy as sa
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .auth import Role
from .forest_identity_lifecycle import Request,Action,require,valid_id,valid_digest
from .forest_identity_record_lab import start,actor,authority,check_request,check_target,fi,lock,now,A,B,ORG,TARGET
from .forest_identity_consent_candidate import TABLE
from .forest_identity_executor_lab import execute


def execute_confirmed(c,request_id,confirmed_digest,initiator_token,approver_token,trust):
    with c.begin_nested():
        start(c)
        require(valid_id(request_id) and valid_digest(confirmed_digest))
        q=fi("requests");row=lock(c,q,q.c.id==request_id)
        r=Request(row["id"],row["organization_id"],row["target_id"],Role(row["target_role"]),
                  row["initiator_id"],row["initiator_authority_id"],Action(row["action"]),
                  row["expected_epoch"],row["binding_sha256"],row["created_at"],row["expires_at"])
        ap=fi("approvals");a=lock(c,ap,ap.c.request_id==request_id)
        at=now(c)
        check_request(r,confirmed_digest,at)
        check_target(c,r)
        require(row["request_digest"]==a["request_digest"]==confirmed_digest
                and a["approver_id"]==B and a["authority_id"]!=r.initiator_authority_id
                and r.created_at<=a["approved_at"]<=at)
        first=actor(c,initiator_token,trust,A)
        second=actor(c,approver_token,trust,B)
        evidence=c.execute(sa.text(f"SELECT * FROM {TABLE} WHERE request_id=:id ORDER BY stage FOR SHARE"),
                           {"id":request_id}).mappings().all()
        require(len(evidence)==2 and [v["stage"] for v in evidence]==["APPROVE","REQUEST"])
        for stage,p,token,v,delegation_id,acted_at in (
            ("REQUEST",first,initiator_token,evidence[1],r.initiator_authority_id,r.created_at),
            ("APPROVE",second,approver_token,evidence[0],a["authority_id"],a["approved_at"])):
            authority(c,r,p.user_id,delegation_id,stage,acted_at,at)
            e=fi("epochs");epoch=lock(c,e,e.c.user_id==p.user_id)
            proofs=fi("proofs");proof=lock(c,proofs,proofs.c.request_id==epoch["last_request_id"])
            d=fi("authorities");delegation=lock(c,d,d.c.id==delegation_id)
            kid=jwt.get_unverified_header(token)["kid"]
            public=trust.keys[kid].public_bytes(Encoding.Raw,PublicFormat.Raw)
            checks={
                "request_id":v["request_id"]==request_id,
                "request_digest":v["request_digest"]==confirmed_digest,
                "organization_id":v["organization_id"]==ORG,
                "target_id":v["target_id"]==TARGET,
                "target_role":v["target_role"]==r.target_role.value,
                "action":v["action"]==r.action.value,
                "actor_id":v["actor_id"]==p.user_id,
                "authority_id":v["authority_id"]==delegation_id,
                "actor_epoch":v["actor_epoch"]==p.identity_epoch==epoch["epoch"],
                "actor_receipt_id":v["actor_receipt_id"]==epoch["last_request_id"],
                "approval_request_id":v["approval_request_id"]==(request_id if stage=="APPROVE" else None),
                "session_time":r.created_at<=v["recorded_at"]<=at<v["session_expires"]==p.session_expires,
                "approval_time":stage!="APPROVE" or v["recorded_at"]==a["approved_at"],
                "issuer":v["issuer"]==trust.issuer,
                "key_id":v["key_id"]==kid,
                "key_digest":v["key_sha256"]==sha256(public).hexdigest(),
                "session_digest":v["session_sha256"]==sha256(token.encode("ascii")).hexdigest(),
                "delegation_digest":v["delegation_sha256"]==delegation["delegation_evidence_sha256"],
                "proof_digest":v["proof_sha256"]==proof["provider_evidence_sha256"],
            }
            failed_checks=[k for k,vv in checks.items() if not vv]
            if failed_checks:
                raise ValueError("Recorded consent provenance mismatch: "+",".join(failed_checks))
        require(evidence[1]["recorded_at"]<=evidence[0]["recorded_at"])
        require(min(first.session_expires,second.session_expires)>now(c))
        result=execute(c,request_id)
        # Roll back the entire wrapper if a credential expired while executing.
        require(min(first.session_expires,second.session_expires)>now(c))
        return dict(result,recorded_authorization_verified=True,
                    authorization_session_epochs=[first.identity_epoch,second.identity_epoch],
                    request_signature_verified=False,production_authorized=False)
