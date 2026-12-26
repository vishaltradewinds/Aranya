"""Rollback-only native authenticated creation and independent approval.

Fixed synthetic HQ identities are seeded as disposable canonical fixtures.
Actual target lifecycle requests and approvals use independent signed sessions,
immutable consent recording, and the confirmed rollback-only executor.
"""
import json,time,sys
from dataclasses import replace
from hashlib import sha256
import jwt
import sqlalchemy as sa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .db import engine,RUNTIME
from .db_security_probe import identity,require,expect_sqlstate
from .forest_identity_consent_candidate import install as install_consent,TABLE as CONSENT
from .forest_identity_confirmed_execution_lab import execute_confirmed
from .forest_identity_restricted_record_lab import install as install_recorders,qualify_permissions,remove as remove_recorders
from .forest_identity_lifecycle import Request,Action
from .forest_identity_execution_probe import stage_fixture
from .forest_identity_record_lab import ORG,A,B,TARGET,HQ,FIELD,fi,now,create_request,approve_request
from .managed_identity_token import trust_snapshot,AUDIENCES

ROOTS=("synthetic-fi-root-a","synthetic-fi-root-b")

def stage_administrators(c):
    """Seed only fixed synthetic HQ identities; lifecycle tests start after this trust anchor.

    The two fixture administrators receive canonical, internally linked epoch-0
    request/approval/receipt/binding/proof records. These are disposable test
    fixtures, not lifecycle executions or evidence of real appointments.
    Subsequent target transitions must use the authenticated recorder and
    immutable REQUEST/APPROVE consent path.
    """
    stage_fixture(c)
    at=now(c)
    for root in ROOTS:
        c.execute(sa.text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:u,:o,'Explicit synthetic root',:r,true,now())"),
                  dict(u=root,o=ORG,r=HQ.value))
    def add(name,**v):c.execute(fi(name).insert().values(**v))
    def delegation(id,actor,role,function,action=Action.ENROLL):
        add("authorities",id=id,actor_id=actor,organization_id=ORG,action=action.value,
            target_role=role.value,function=function,delegation_evidence_sha256="a"*64,
            valid_from=at-60,valid_until=at+600,active=True)
    for suffix,user in (("a",A),("b",B)):
        rid="synthetic-fi-hq-seed-"+suffix
        request_authority=rid+"-root-a"
        approval_authority=rid+"-root-b"
        delegation(request_authority,ROOTS[0],HQ,"REQUEST")
        delegation(approval_authority,ROOTS[1],HQ,"APPROVE")
        binding=sha256(user.encode("ascii")).hexdigest()
        request=Request(rid,ORG,user,HQ,ROOTS[0],request_authority,Action.ENROLL,
                        None,binding,at-20,at+300)
        digest=request.digest()
        add("requests",id=rid,organization_id=ORG,target_id=user,initiator_id=ROOTS[0],
            initiator_authority_id=request_authority,action="ENROLL",target_role=HQ.value,
            authority_function="REQUEST",expected_epoch=None,binding_sha256=binding,
            request_digest=digest,created_at=request.created_at,expires_at=request.expires_at)
        add("approvals",request_id=rid,organization_id=ORG,target_id=user,initiator_id=ROOTS[0],
            initiator_authority_id=request_authority,approver_id=ROOTS[1],authority_id=approval_authority,
            action="ENROLL",target_role=HQ.value,authority_function="APPROVE",
            request_digest=digest,approved_at=at-10)
        add("proofs",request_id=rid,user_id=user,binding_sha256=binding,
            provider_evidence_sha256=sha256(("synthetic-provider:"+user).encode("ascii")).hexdigest(),
            action="ENROLL",verified_at=at-30,valid_until=at+300,revoked=False)
        add("receipts",request_id=rid,target_id=user,action="ENROLL",request_digest=digest,
            result_digest=sha256(("synthetic-fixture-seed:"+user).encode("ascii")).hexdigest(),
            before_epoch=None,after_epoch=0,executed_at=at-5)
        add("bindings",user_id=user,binding_sha256=binding,request_id=rid,
            action="ENROLL",bound_at=at-5)
        add("epochs",user_id=user,epoch=0,last_request_id=rid,binding_sha256=binding)
        c.execute(sa.text("UPDATE users SET active=true WHERE id=:u AND organization_id=:o"),
                  {"u":user,"o":ORG})
    return at,add,delegation

def run(*,retain_fixture=False):
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            if retain_fixture:
                require(c.execute(sa.text("SELECT count(*) FROM organizations")).scalar_one()==0
                    and c.execute(sa.text("SELECT count(*) FROM users")).scalar_one()==0,"Fresh disposable database required")
            at,add,delegation=stage_administrators(c)
            install_recorders(c)
            restricted_denials=qualify_permissions(c)
            require(restricted_denials==62,"Unexpected recording privilege inventory")
            key=Ed25519PrivateKey.generate()
            issuer="https://forest-record-fixture.example.test"
            trust=trust_snapshot(issuer,"forest",{"fixture":key.public_key().public_bytes_raw().hex()})
            def sign(user,epoch=0):
                t=int(time.time())
                return jwt.encode(dict(sub=user,org=ORG,role=HQ.value,domain="forest",epoch=epoch,
                    iat=t,exp=t+120,iss=issuer,aud=AUDIENCES["forest"]),key,algorithm="EdDSA",headers={"kid":"fixture"})
            rid="synthetic-fi-auth-enroll";da=rid+"-a";db=rid+"-b"
            delegation(da,A,FIELD,"REQUEST");delegation(db,B,FIELD,"APPROVE")
            r=Request(rid,ORG,TARGET,FIELD,A,da,Action.ENROLL,None,"b"*64,now(c),at+300)
            digest=r.digest()
            def count(name):return c.execute(sa.select(sa.func.count()).select_from(fi(name))).scalar_one()
            def consent_count():return c.execute(sa.text("SELECT count(*) FROM "+CONSENT)).scalar_one()
            denials=0
            def deny(fn):
                nonlocal denials
                before=(count("requests"),count("approvals"),count("receipts"),consent_count())
                try:fn()
                except (ValueError,jwt.InvalidTokenError):pass
                else:raise RuntimeError("Unexpected recording authorization")
                require(before==(count("requests"),count("approvals"),count("receipts"),consent_count()),"Denied recording mutated history")
                denials+=1
            deny(lambda:create_request(c,r,digest,sign(ROOTS[0]),trust))
            deny(lambda:create_request(c,r,digest,sign(B),trust))
            deny(lambda:create_request(c,r,digest,sign(A,1),trust))
            deny(lambda:create_request(c,r,"f"*64,sign(A),trust))
            deny(lambda:create_request(c,replace(r,target_id=A),digest,sign(A),trust))
            token_a=sign(A)
            require(create_request(c,r,digest,token_a,trust)["request_digest"]==digest,"Authenticated request failed")
            deny(lambda:create_request(c,r,digest,sign(A),trust))
            deny(lambda:approve_request(c,rid,digest,db,sign(A),trust))
            deny(lambda:approve_request(c,rid,"f"*64,db,sign(B),trust))
            c.execute(fi("authorities").update().where(fi("authorities").c.id==db).values(active=False))
            deny(lambda:approve_request(c,rid,digest,db,sign(B),trust))
            c.execute(fi("authorities").update().where(fi("authorities").c.id==db).values(active=True))
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id=="synthetic-fi-hq-seed-b").values(revoked=True))
            deny(lambda:approve_request(c,rid,digest,db,sign(B),trust))
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id=="synthetic-fi-hq-seed-b").values(revoked=False))
            token_b=sign(B)
            require(approve_request(c,rid,digest,db,token_b,trust)["request_digest"]==digest,"Independent approval failed")
            deny(lambda:approve_request(c,rid,digest,db,sign(B),trust))
            require(count("requests")==3 and count("approvals")==3 and count("receipts")==2,"Unexpected recording ledger")
            rows=c.execute(sa.text("SELECT stage,actor_id,actor_epoch,actor_receipt_id,request_digest FROM "+CONSENT+" ORDER BY stage")).all()
            require([tuple(x) for x in rows]==[("APPROVE",B,0,"synthetic-fi-hq-seed-b",digest),
                ("REQUEST",A,0,"synthetic-fi-hq-seed-a",digest)],"Consent provenance mismatch")
            for sql in ("UPDATE "+CONSENT+" SET actor_epoch=actor_epoch","DELETE FROM "+CONSENT,"TRUNCATE "+CONSENT):
                expect_sqlstate(c,sql,"23514")
            # Simulate an unavailable restricted recorder without DDL. Dropping
            # the consent table invalidates PostgreSQL's cached composite row type
            # inside the still-open lab transaction, obscuring the real fail-closed
            # behavior with a cache-lookup error. A missing function is the precise
            # boundary failure and preserves the canonical immutable table/type.
            from sqlalchemy.exc import DBAPIError
            from . import forest_identity_restricted_record_lab as restricted_lab
            original_request_function=restricted_lab.FUNCTIONS["REQUEST"]
            try:
                restricted_lab.FUNCTIONS["REQUEST"]="public.aranya_fixture_missing_record_request"
                missing_recorder_request=replace(r,request_id="synthetic-fi-auth-missing-recorder")
                missing_recorder_digest=missing_recorder_request.digest()
                try:create_request(c,missing_recorder_request,missing_recorder_digest,sign(A),trust)
                except DBAPIError:pass
                else:raise RuntimeError("Recording succeeded without restricted recorder")
                require(count("requests")==3,"Unaudited request survived")
            finally:
                restricted_lab.FUNCTIONS["REQUEST"]=original_request_function
            require(consent_count()==2,"Canonical provenance changed during recorder denial")
            require(c.execute(sa.text("SELECT active FROM users WHERE id=:u"),{"u":TARGET}).scalar_one() is False,"Recording activated target")
            # Explicit proof belongs to the independent provider fixture, not
            # either administrator. Execution may not synthesize this evidence.
            add("proofs",request_id=rid,user_id=TARGET,binding_sha256=r.binding_sha256,
                provider_evidence_sha256="d"*64,action="ENROLL",verified_at=at-1,valid_until=at+300,revoked=False)
            execution_denials=0
            def run_confirmed(a_token=token_a,b_token=token_b,digest_value=digest):
                return execute_confirmed(c,rid,digest_value,a_token,b_token,trust)
            def execution_deny(fn):
                nonlocal execution_denials
                before=(count("requests"),count("approvals"),count("receipts"),consent_count())
                try:fn()
                except (ValueError,jwt.InvalidTokenError):pass
                else:raise RuntimeError("Unexpected confirmed execution")
                require(before==(count("requests"),count("approvals"),count("receipts"),consent_count()),"Denied execution changed ledger")
                execution_denials+=1
            execution_deny(lambda:run_confirmed(digest_value="f"*64))
            execution_deny(lambda:run_confirmed(token_b,token_a))
            # Generate a different, otherwise valid token for the same actor.
            t=int(time.time())
            renewed=jwt.encode(dict(sub=A,org=ORG,role=HQ.value,domain="forest",epoch=0,iat=t,exp=t+119,
               iss=issuer,aud=AUDIENCES["forest"]),key,algorithm="EdDSA",headers={"kid":"fixture"})
            require(renewed!=token_a,"Fixture credential collision")
            execution_deny(lambda:run_confirmed(renewed,token_b))
            for table,where,column,wrong,original in (
                ("authorities",fi("authorities").c.id==db,"active",False,True),
                ("authorities",fi("authorities").c.id==db,"delegation_evidence_sha256","e"*64,"a"*64),
                ("proofs",fi("proofs").c.request_id=="synthetic-fi-hq-seed-a","revoked",True,False),
                ("proofs",fi("proofs").c.request_id=="synthetic-fi-hq-seed-b","provider_evidence_sha256","e"*64,
                 sha256(("synthetic-provider:"+B).encode("ascii")).hexdigest()),
                ("proofs",fi("proofs").c.request_id==rid,"revoked",True,False)):
                c.execute(fi(table).update().where(where).values({column:wrong}))
                execution_deny(run_confirmed)
                c.execute(fi(table).update().where(where).values({column:original}))
            # Simulate missing provenance at the confirmed-executor boundary
            # without dropping the immutable canonical table. This keeps the
            # outer PostgreSQL transaction and subsequent proof intact.
            from . import forest_identity_confirmed_execution_lab as confirmed_lab
            original_consent_table=confirmed_lab.TABLE
            try:
                confirmed_lab.TABLE=CONSENT+"_missing"
                try:run_confirmed()
                except DBAPIError:pass
                else:raise RuntimeError("Execution bypassed missing provenance")
                require(count("receipts")==2,"Unaudited receipt survived")
            finally:
                confirmed_lab.TABLE=original_consent_table
            require(c.execute(sa.text("SELECT active FROM users WHERE id=:u"),{"u":TARGET}).scalar_one() is False,"Rejected execution activated target")
            result=run_confirmed()
            require(result["next_epoch"]==0 and result["recorded_authorization_verified"] is True,"Confirmed enrollment failed")
            require(count("receipts")==3 and count("epochs")==3 and consent_count()==2,"Confirmed enrollment ledger mismatch")
            require(c.execute(sa.text("SELECT active FROM users WHERE id=:u"),{"u":TARGET}).scalar_one() is True,"Confirmed enrollment did not activate target")
            execution_deny(run_confirmed)
            if retain_fixture:
                # Generate a second fully authenticated transition from the
                # actual canonical enrollment, not fabricated consent rows.
                rrid="synthetic-fi-auth-revoke"
                rda,rdb=rrid+"-a",rrid+"-b"
                delegation(rda,A,FIELD,"REQUEST",Action.REVOKE)
                delegation(rdb,B,FIELD,"APPROVE",Action.REVOKE)
                rr=Request(rrid,ORG,TARGET,FIELD,A,rda,Action.REVOKE,0,r.binding_sha256,now(c),at+300)
                ta,tb=sign(A),sign(B)
                require(create_request(c,rr,rr.digest(),ta,trust)["request_digest"]==rr.digest(),"Recovery request failed")
                require(approve_request(c,rrid,rr.digest(),rdb,tb,trust)["request_digest"]==rr.digest(),"Recovery approval failed")
                require(execute_confirmed(c,rrid,rr.digest(),ta,tb,trust)["next_epoch"]==1,"Confirmed recovery revoke failed")
                # Evidence may be revoked after valid historical recording.
                c.execute(fi("proofs").update().where(fi("proofs").c.request_id=="synthetic-fi-hq-seed-b").values(revoked=True))
                c.execute(fi("authorities").update().where(fi("authorities").c.id==rdb).values(active=False))
                require(count("receipts")==4 and consent_count()==4,"Unexpected populated provenance")
                require(c.execute(sa.text("SELECT active FROM users WHERE id=:u"),{"u":TARGET}).scalar_one() is False,"Recovery target still active")
            report=dict(enrolled_fixture_hq_accounts=2,explicit_unbound_roots=2,authenticated_requests=1,
                        independent_approvals=1,recording_denials=denials,target_activation=False,
                        consent_records=2,immutable_consent_denials=3,missing_storage_atomic_denial=True,
                        confirmed_enrollment=1,confirmed_execution_denials=execution_denials,
                        missing_execution_provenance_denied=True,confirmed_execution_rollback_only=True,
                        rollback_only=True,production_authorized=False,statutory_authority_verified=False)
            remove_recorders(c)
            report.update(restricted_recording_role_denials=restricted_denials,restricted_recording_roles_removed=True)
            if retain_fixture:
                tx.commit()
                report.update(rollback_only=False,confirmed_execution_rollback_only=False,
                    consent_records=4,authenticated_requests=2,independent_approvals=2,
                    confirmed_revocation=1,retained_disposable_fixture=True)
        finally:
            if tx.is_active:tx.rollback()
    if retain_fixture:
        with engine.connect() as c:
            identity(c)
            require(c.execute(sa.text("SELECT count(*) FROM "+CONSENT)).scalar_one()==4,"Committed provenance missing")
        return report
    with engine.connect() as c:
        identity(c)
        require(c.execute(sa.text("SELECT count(*) FROM organizations WHERE id=:o"),{"o":ORG}).scalar_one()==0,"Fixture escaped rollback")
        require(c.execute(sa.text("SELECT count(*) FROM forest_identity_requests")).scalar_one()==0,"Requests escaped rollback")
        require(c.execute(sa.text("SELECT count(*) FROM "+CONSENT)).scalar_one()==0,"Consent records escaped rollback")
    return report

if __name__=="__main__":
    require(sys.argv[1:] in ([],["--retain-disposable-recovery-fixture"]),"Unexpected arguments")
    print(json.dumps(run(retain_fixture=bool(sys.argv[1:])),sort_keys=True))
