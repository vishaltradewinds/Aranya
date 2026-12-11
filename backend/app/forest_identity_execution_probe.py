"""Rollback-only synthetic transition acceptance on canonical migrated tables."""
import json
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
import time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .managed_identity_token import trust_snapshot, verify_session, AUDIENCES
from .forest_identity_session_lab import install, resolve, check_privileges, ROLE as SESSION_ROLE
from .db import Base, engine, RUNTIME
from .auth import Role
from .forest_identity_lifecycle import Request, Action
from .forest_identity_executor_lab import execute, ORG, PREFIX
from .db_security_probe import identity, require


def stage_fixture(c):
    def t(name):return Base.metadata.tables[name]
    def fi(name):return t("forest_identity_"+name)
    def add(name,**v):c.execute(t(name).insert().values(**v))
    def count(name):return c.execute(sa.select(sa.func.count()).select_from(fi(name))).scalar_one()
    require(all(count(n)==0 for n in ("authorities","requests","approvals","receipts","bindings","proofs","epochs")),"Existing forest identity data")
    now=c.execute(sa.text("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint")).scalar_one()
    c.execute(sa.text("INSERT INTO organizations(id,name,org_type,created_at) VALUES (:id,'Synthetic identity fixture','FOREST_DEPARTMENT',now())"),{"id":ORG})
    a,b,target=(PREFIX+x for x in ("hq-a","hq-b","target"))
    for user,role,active in ((a,"FOREST_HEADQUARTERS",True),(b,"FOREST_HEADQUARTERS",True),(target,"FOREST_FIELD",False)):
        c.execute(sa.text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:u,:o,'Synthetic fixture',:r,:a,now())"),dict(u=user,o=ORG,r=role,a=active))
    def stage(action,expected,suffix):
        key=PREFIX+suffix
        ids=[key+"-a",key+"-b"]
        for ident,actor,function in zip(ids,(a,b),("REQUEST","APPROVE")):
            add("forest_identity_authorities",id=ident,actor_id=actor,organization_id=ORG,action=action.value,
                target_role="FOREST_FIELD",function=function,delegation_evidence_sha256="a"*64,
                valid_from=now-60,valid_until=now+600,active=True)
        req=Request(key,ORG,target,Role.FOREST_FIELD,a,ids[0],action,expected,"b"*64,now-20,now+300)
        add("forest_identity_requests",id=key,organization_id=ORG,target_id=target,initiator_id=a,
            initiator_authority_id=ids[0],action=action.value,target_role="FOREST_FIELD",expected_epoch=expected,
            binding_sha256=req.binding_sha256,request_digest=req.digest(),created_at=req.created_at,expires_at=req.expires_at)
        add("forest_identity_approvals",request_id=key,organization_id=ORG,target_id=target,initiator_id=a,
            initiator_authority_id=ids[0],approver_id=b,authority_id=ids[1],action=action.value,
            target_role="FOREST_FIELD",request_digest=req.digest(),approved_at=now-10)
        if action is not Action.REVOKE:
            add("forest_identity_proofs",request_id=key,user_id=target,binding_sha256="b"*64,
                provider_evidence_sha256="c"*64,action=action.value,verified_at=now-30,valid_until=now+300,revoked=False)
        return key,ids[1]
    return stage,count,target,fi


def run():
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Integrated lab required")
    with engine.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            stage,count,target,fi=stage_fixture(c)
            install(c)
            key=Ed25519PrivateKey.generate()
            issuer="https://forest-fixture.example.test"
            trust=trust_snapshot(issuer,"forest",{"fixture":key.public_key().public_bytes_raw().hex()})
            def sign(epoch,**changes):
                now=int(time.time())
                claims=dict(sub=target,org=ORG,role="FOREST_FIELD",domain="forest",epoch=epoch,
                            iat=now,exp=now+120,iss=issuer,aud=AUDIENCES["forest"])
                return jwt.encode(claims|changes,key,algorithm="EdDSA",headers={"kid":"fixture"})
            def session(token,expected):
                c.exec_driver_sql(f"SET LOCAL ROLE {SESSION_ROLE}")
                try:
                    try:
                        principal=verify_session(token,trust,lambda u,o,d:resolve(c,u,o,d))
                    except (ValueError,jwt.InvalidTokenError):
                        require(expected is None,"Current fixture session denied")
                    else:
                        require(expected is not None and principal.identity_epoch==expected,"Unexpected session accepted")
                finally:
                    c.exec_driver_sql("RESET ROLE")
            c.exec_driver_sql(f"SET LOCAL ROLE {SESSION_ROLE}")
            try:check_privileges(c)
            finally:c.exec_driver_sql("RESET ROLE")
            old_token=sign(0)
            session(old_token,None)

            def denied(key):
                before=count("receipts")
                try:execute(c,key)
                except ValueError:pass
                else:raise RuntimeError("Unexpected lifecycle success")
                require(count("receipts")==before,"Rejected transition left receipt")
            def state(epoch,active):
                row=c.execute(sa.text("SELECT e.epoch,u.active FROM forest_identity_epochs e JOIN users u ON u.id=e.user_id WHERE u.id=:id"),{"id":target}).one()
                require(tuple(row)==(epoch,active),"Unexpected current identity")
            enroll,authority=stage(Action.ENROLL,None,"enroll")
            # Inject a late failure after receipt/binding/epoch INSERTs but
            # before the canonical user state update completes.
            c.exec_driver_sql("""CREATE FUNCTION public.aranya_fixture_fi_reject_activation() RETURNS trigger
                LANGUAGE plpgsql AS $fi_failure$ BEGIN
                IF NEW.id='synthetic-fi-target' THEN
                    RAISE EXCEPTION 'Synthetic late identity failure' USING ERRCODE='23514';
                END IF; RETURN NEW; END; $fi_failure$""")
            c.exec_driver_sql("""CREATE TRIGGER synthetic_fi_failure BEFORE UPDATE ON public.users
                FOR EACH ROW EXECUTE FUNCTION public.aranya_fixture_fi_reject_activation()""")
            try:
                execute(c,enroll)
            except DBAPIError as exc:
                require(getattr(exc.orig,"sqlstate",None)=="23514","Unexpected injected failure")
            else:
                raise RuntimeError("Injected failure did not abort enrollment")
            require(count("receipts")==0 and count("bindings")==0 and count("epochs")==0,
                    "Partial enrollment escaped savepoint")
            require(c.execute(sa.text("SELECT active FROM users WHERE id=:id"),{"id":target}).scalar_one() is False,
                    "Target activation escaped savepoint")
            c.exec_driver_sql("DROP TRIGGER synthetic_fi_failure ON public.users")
            c.exec_driver_sql("DROP FUNCTION public.aranya_fixture_fi_reject_activation()")
            require(execute(c,enroll)["next_epoch"]==0,"Enrollment failed");state(0,True);denied(enroll)
            session(old_token,0)
            session(sign(1),None)
            session(sign(0,org="foreign"),None)
            session(sign(0,role="FOREST_IT"),None)
            session(sign(0,aud=AUDIENCES["economy"]),None)
            stale,_=stage(Action.REVOKE,1,"stale");denied(stale);state(0,True)
            revoke,authority=stage(Action.REVOKE,0,"revoke")
            c.execute(fi("authorities").update().where(fi("authorities").c.id==authority).values(active=False))
            denied(revoke);state(0,True)
            c.execute(fi("authorities").update().where(fi("authorities").c.id==authority).values(active=True))
            require(execute(c,revoke)["next_epoch"]==1,"Revocation failed");state(1,False)
            session(old_token,None)
            session(sign(1),None)
            react,_=stage(Action.REACTIVATE,1,"reactivate")
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==react).values(revoked=True))
            denied(react);state(1,False)
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==react).values(revoked=False))
            require(execute(c,react)["next_epoch"]==2,"Reactivation failed");state(2,True)
            session(old_token,None)
            renewed_token=sign(2)
            session(renewed_token,2)
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==react).values(revoked=True))
            session(renewed_token,None)
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==react).values(revoked=False))
            session(renewed_token,2)
            require(count("receipts")==3 and count("bindings")==1 and count("epochs")==1,"Invalid ledger")
            report=dict(synthetic_transitions=3,denied_transitions=4,injected_failure_rollback=1,final_epoch=2,
                        rollback_only=True,production_authorized=False,production_token_issued=False,
                        synthetic_session_checks=12,restricted_table_denials=18,foreign_projection_denials=2)
        finally:
            tx.rollback()
    with engine.connect() as c:
        require(c.execute(sa.text("SELECT count(*) FROM organizations WHERE id=:id"),{"id":ORG}).scalar_one()==0,"Fixture escaped rollback")
        require(c.execute(sa.text("SELECT count(*) FROM forest_identity_receipts")).scalar_one()==0,"Receipts escaped rollback")
        require(c.execute(sa.text("SELECT count(*) FROM pg_roles WHERE rolname=:role"),{"role":SESSION_ROLE}).scalar_one()==0,"Fixture role escaped rollback")
        require(c.execute(sa.text("SELECT to_regprocedure('public.aranya_fixture_fi_resolve(text,text)') IS NULL")).scalar_one(),"Fixture function escaped rollback")
    return report


if __name__=="__main__":print(json.dumps(run(),sort_keys=True))
