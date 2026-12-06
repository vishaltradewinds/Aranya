"""Disposable PostgreSQL 16 identity execution/privilege probes.

Pre-authorized synthetic fixtures only. No production grants, migration,
issuer or live endpoint. Direct LOGIN probe commits only synthetic fixtures.
"""
import json
import jwt
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
from sqlalchemy import text, create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .schema_readiness import check_runtime_role
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .commercial_identity_lifecycle import Request, Action

SCHEMA = "aranya_identity_probe"
ROLE = "aranya_probe_identity_exec"
ORG = "identity-probe-org"
A, B, TARGET = "identity-probe-a", "identity-probe-b", "identity-probe-target"
FN = SCHEMA + ".execute_transition"
SESSION_FN = SCHEMA + ".session_current"
ENROLL_FN = SCHEMA + ".enroll"
NEW = "identity-probe-new"


def setup(c):
    identity(c)
    require(scalar(c, "SELECT to_regnamespace(:s) IS NULL", {"s": SCHEMA}), "Probe schema exists")
    require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname=:r", {"r": ROLE}) == 0, "Probe role exists")
    c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:id,'Identity probe','COMMERCIAL',now())"), {"id": ORG})
    for uid, role in ((A, "ADMIN"), (B, "ADMIN"), (TARGET, "PRODUCER")):
        c.execute(text("INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:id,:org,'Identity probe',:role,true,now())"), {"id": uid, "org": ORG, "role": role})
    c.exec_driver_sql(f"CREATE ROLE {ROLE} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"CREATE SCHEMA {SCHEMA}")
    c.exec_driver_sql(f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC")
    c.exec_driver_sql(f"CREATE TABLE {SCHEMA}.authority (user_id text PRIMARY KEY, org text NOT NULL, ref text NOT NULL, active boolean NOT NULL)")
    c.exec_driver_sql(f"CREATE TABLE {SCHEMA}.versions (user_id text PRIMARY KEY, version integer NOT NULL CHECK(version>=0))")
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.requests (
        id text PRIMARY KEY, org text NOT NULL, target text NOT NULL,
        initiator text NOT NULL, approver text NOT NULL, ref text NOT NULL,
        digest text NOT NULL, approval_digest text NOT NULL, expected integer NOT NULL,
        expires bigint NOT NULL, action text NOT NULL DEFAULT 'REVOKE' CHECK(action IN ('REVOKE','ACTIVATE')), consumed boolean NOT NULL DEFAULT false,
        CHECK (initiator<>approver AND initiator<>target AND approver<>target))""")
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.receipts (
        id text PRIMARY KEY, digest text NOT NULL, target text NOT NULL,
        version integer NOT NULL)""")
    for uid in (A, B):
        c.execute(text(f"INSERT INTO {SCHEMA}.authority VALUES (:id,:org,'fixture-authority',true)"), {"id": uid, "org": ORG})
    c.execute(text(f"INSERT INTO {SCHEMA}.versions VALUES (:id,3)"), {"id": TARGET})
    expires = int(scalar(c, "SELECT extract(epoch FROM clock_timestamp())::bigint")) + 300
    request = Request("r", ORG, TARGET, A, Action.REVOKE, 3, expires, "fixture-authority")
    c.execute(text(f"""INSERT INTO {SCHEMA}.requests
        (id,org,target,initiator,approver,ref,digest,approval_digest,expected,expires)
        VALUES ('r',:org,:target,:a,:b,'fixture-authority',:digest,:digest,3,:expires)"""),
        {"org": ORG, "target": TARGET, "a": A, "b": B, "digest": request.digest(), "expires": expires})
    activation = Request("activate", ORG, TARGET, A, Action.ACTIVATE, 4, expires, "fixture-authority")
    c.execute(text(f"""INSERT INTO {SCHEMA}.requests
        (id,org,target,initiator,approver,ref,digest,approval_digest,expected,expires,action)
        VALUES ('activate',:org,:target,:a,:b,'fixture-authority',:digest,:digest,4,:expires,'ACTIVATE')"""),
        {"org": ORG, "target": TARGET, "a": A, "b": B, "digest": activation.digest(), "expires": expires})
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $aranya_body$
        DECLARE q record; n integer;
        BEGIN
          SELECT * INTO q FROM {SCHEMA}.requests WHERE id=p_id FOR UPDATE;
          IF NOT FOUND OR q.consumed OR q.digest<>q.approval_digest OR
             q.expires<=extract(epoch FROM clock_timestamp()) THEN
             RAISE EXCEPTION 'Invalid approval' USING ERRCODE='42501'; END IF;
          -- Lock all affected canonical rows in deterministic order.
          PERFORM id FROM public.users WHERE id IN (q.initiator,q.approver,q.target)
            ORDER BY id FOR UPDATE;
          PERFORM id FROM public.organizations WHERE id=q.org AND org_type<>'FOREST_DEPARTMENT' FOR SHARE;
          IF NOT FOUND THEN RAISE EXCEPTION 'Invalid domain' USING ERRCODE='42501'; END IF;
          PERFORM user_id FROM {SCHEMA}.authority WHERE user_id IN (q.initiator,q.approver)
            ORDER BY user_id FOR UPDATE;
          SELECT count(*) INTO n FROM public.users u JOIN {SCHEMA}.authority a ON a.user_id=u.id
            WHERE u.id IN (q.initiator,q.approver) AND u.active AND u.role='ADMIN'
              AND u.organization_id=q.org AND a.org=q.org AND a.ref=q.ref AND a.active;
          IF n<>2 THEN RAISE EXCEPTION 'Invalid authority' USING ERRCODE='42501'; END IF;
          UPDATE {SCHEMA}.versions SET version=version+1 WHERE user_id=q.target AND version=q.expected;
          IF NOT FOUND THEN RAISE EXCEPTION 'Stale version' USING ERRCODE='42501'; END IF;
          UPDATE public.users SET active=(q.action='ACTIVATE') WHERE id=q.target AND organization_id=q.org AND active=(q.action='REVOKE')
            AND role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','COMPLIANCE','RESEARCH');
          IF NOT FOUND THEN RAISE EXCEPTION 'Invalid target' USING ERRCODE='42501'; END IF;
          UPDATE {SCHEMA}.requests SET consumed=true WHERE id=p_id;
          INSERT INTO {SCHEMA}.receipts VALUES (p_id,q.digest,q.target,q.expected+1);
          RETURN q.expected+1;
        END $aranya_body$""")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA}, public TO {ROLE}")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {ROLE}")
    # Lab-only verification of trusted signed claims, restricted to this target.
    c.exec_driver_sql(f"""CREATE FUNCTION {SESSION_FN}(p_id text,p_org text,p_role text,p_epoch integer)
        RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $aranya_body$
        SELECT EXISTS(SELECT 1 FROM public.users u
          JOIN public.organizations o ON o.id=u.organization_id
          JOIN {SCHEMA}.versions v ON v.user_id=u.id
          WHERE u.id=p_id AND u.id='{TARGET}' AND u.organization_id=p_org
            AND u.organization_id='{ORG}' AND u.role=p_role AND u.active
            AND o.org_type<>'FOREST_DEPARTMENT' AND v.version=p_epoch)
        $aranya_body$""")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {SESSION_FN}(text,text,text,integer) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {SESSION_FN}(text,text,text,integer) TO {ROLE}")



def setup_enrollment(c):
    """Owner-prepared synthetic evidence, not a real invitation issuer."""
    from .commercial_identity_invitation import Invitation
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.invitations (
        id text PRIMARY KEY, target text NOT NULL, role text NOT NULL,
        initiator text NOT NULL, approver text NOT NULL, org text NOT NULL,
        ref text NOT NULL, binding text NOT NULL, digest text NOT NULL,
        approval_digest text NOT NULL, expires bigint NOT NULL,
        consumed boolean NOT NULL DEFAULT false,
        CHECK(initiator<>approver AND initiator<>target AND approver<>target))""")
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.proofs (
        id text PRIMARY KEY, target text NOT NULL, binding text NOT NULL, verified boolean NOT NULL)""")
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.bindings (
        binding text PRIMARY KEY, user_id text UNIQUE NOT NULL)""")
    c.exec_driver_sql(f"""CREATE TABLE {SCHEMA}.enrollment_receipts (
        id text PRIMARY KEY, target text NOT NULL, digest text NOT NULL, approver text NOT NULL)""")
    expires = int(scalar(c,"SELECT extract(epoch FROM clock_timestamp())::bigint"))+300
    binding = "a"*64
    for iid,target in (("enroll",NEW),("duplicate","identity-probe-duplicate")):
        invitation=Invitation(iid,ORG,target,A,"PRODUCER",binding,"fixture-authority",expires)
        c.execute(text(f"""INSERT INTO {SCHEMA}.invitations
            (id,target,role,initiator,approver,org,ref,binding,digest,approval_digest,expires)
            VALUES (:id,:target,'PRODUCER',:a,:b,:org,'fixture-authority',:binding,:digest,:digest,:expires)"""),
            {"id":iid,"target":target,"a":A,"b":B,"org":ORG,"binding":binding,
             "digest":invitation.digest(),"expires":expires})
        c.execute(text(f"INSERT INTO {SCHEMA}.proofs VALUES (:id,:target,:binding,true)"),
                  {"id":iid,"target":target,"binding":binding})
    activation=Request("activate-new",ORG,NEW,A,Action.ACTIVATE,0,expires,"fixture-authority")
    c.execute(text(f"""INSERT INTO {SCHEMA}.requests
        (id,org,target,initiator,approver,ref,digest,approval_digest,expected,expires,action)
        VALUES ('activate-new',:org,:target,:a,:b,'fixture-authority',:digest,:digest,0,:expires,'ACTIVATE')"""),
        {"org":ORG,"target":NEW,"a":A,"b":B,"digest":activation.digest(),"expires":expires})
    c.exec_driver_sql(f"""CREATE FUNCTION {ENROLL_FN}(p_id text) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $aranya_enroll$
        DECLARE q record; n integer;
        BEGIN
          IF session_user<>'{ROLE}' THEN
            RAISE EXCEPTION 'Restricted enrollment login required' USING ERRCODE='42501'; END IF;
          SELECT * INTO q FROM {SCHEMA}.invitations WHERE id=p_id FOR UPDATE;
          IF NOT FOUND OR q.consumed OR q.digest<>q.approval_digest
             OR q.expires<=extract(epoch FROM clock_timestamp()) OR q.org<>'{ORG}'
             OR q.role NOT IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH')
             OR q.binding !~ '^[0-9a-f]{{64}}$' THEN
            RAISE EXCEPTION 'Invalid invitation' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.users WHERE id IN(q.initiator,q.approver) ORDER BY id FOR UPDATE;
          PERFORM id FROM public.organizations WHERE id=q.org AND org_type<>'FOREST_DEPARTMENT' FOR UPDATE;
          IF NOT FOUND THEN RAISE EXCEPTION 'Invalid domain' USING ERRCODE='42501'; END IF;
          PERFORM user_id FROM {SCHEMA}.authority WHERE user_id IN(q.initiator,q.approver) ORDER BY user_id FOR UPDATE;
          SELECT count(*) INTO n FROM public.users u JOIN {SCHEMA}.authority a ON a.user_id=u.id
            WHERE u.id IN(q.initiator,q.approver) AND u.active AND u.role='ADMIN'
              AND u.organization_id=q.org AND a.org=q.org AND a.ref=q.ref AND a.active;
          IF n<>2 THEN RAISE EXCEPTION 'Invalid authority' USING ERRCODE='42501'; END IF;
          PERFORM id FROM {SCHEMA}.proofs WHERE id=p_id AND target=q.target AND binding=q.binding AND verified FOR SHARE;
          IF NOT FOUND OR EXISTS(SELECT 1 FROM public.users WHERE id=q.target)
             OR EXISTS(SELECT 1 FROM {SCHEMA}.bindings WHERE binding=q.binding) THEN
            RAISE EXCEPTION 'Invalid or duplicate identity' USING ERRCODE='42501'; END IF;
          INSERT INTO public.users(id,organization_id,name,role,active,created_at)
            VALUES(q.target,q.org,'Synthetic inactive stakeholder',q.role,false,clock_timestamp());
          INSERT INTO {SCHEMA}.versions VALUES(q.target,0);
          INSERT INTO {SCHEMA}.bindings VALUES(q.binding,q.target);
          UPDATE {SCHEMA}.invitations SET consumed=true WHERE id=p_id;
          INSERT INTO {SCHEMA}.enrollment_receipts VALUES(p_id,q.target,q.digest,q.approver);
          RETURN 0;
        END $aranya_enroll$""")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {ENROLL_FN}(text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {ENROLL_FN}(text) TO {ROLE}")


def qualify_enrollment(owner,restricted):
    checks=0
    with restricted.begin() as c:
        for sql in (
            f"SELECT * FROM {SCHEMA}.proofs",
            f"UPDATE {SCHEMA}.proofs SET verified=true WHERE false",
            f"UPDATE {SCHEMA}.invitations SET consumed=false WHERE false",
            f"INSERT INTO {SCHEMA}.bindings VALUES('x','x')",
            f"DELETE FROM {SCHEMA}.enrollment_receipts WHERE false",
            f"SELECT {ENROLL_FN}('unknown')",
            f"SELECT {FN}('activate-new')",
        ):
            expect_sqlstate(c,sql,"42501")
            checks+=1
    def state(c):
        return tuple(c.execute(text(f"""SELECT
            (SELECT count(*) FROM public.users WHERE id=:id),
            (SELECT count(*) FROM {SCHEMA}.versions WHERE user_id=:id),
            (SELECT count(*) FROM {SCHEMA}.bindings WHERE user_id=:id),
            (SELECT consumed FROM {SCHEMA}.invitations WHERE id='enroll'),
            (SELECT count(*) FROM {SCHEMA}.enrollment_receipts)"""),{"id":NEW}).one())
    with restricted.connect() as c:
        tx=c.begin()
        try:
            require(scalar(c,f"SELECT {ENROLL_FN}('enroll')")==0,"Tentative enrollment failed")
        finally:
            tx.rollback()
    with owner.connect() as c:
        require(state(c)==(0,0,0,False,0),"Enrollment rollback leaked state")
        checks+=1
    barrier=Barrier(2,timeout=10)
    def submit():
        try:
            with restricted.begin() as c:
                c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                barrier.wait()
                require(scalar(c,f"SELECT {ENROLL_FN}('enroll')")==0,"Wrong initial version")
            return "committed"
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None)!="42501":
                raise
            return "denied"
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks=[pool.submit(submit) for _ in range(2)]
        outcomes=sorted(t.result(timeout=30) for t in tasks)
    require(outcomes==["committed","denied"],"Enrollment concurrency failed")
    checks+=2
    with owner.connect() as c:
        require(state(c)==(1,1,1,True,1),"Enrollment state mismatch")
        require(scalar(c,"SELECT NOT active FROM public.users WHERE id=:id",{"id":NEW}),"Initial account active")
        checks+=2
    with restricted.begin() as c:
        expect_sqlstate(c,f"SELECT {ENROLL_FN}('enroll')","42501")
        expect_sqlstate(c,f"SELECT {ENROLL_FN}('duplicate')","42501")
        require(scalar(c,f"SELECT {FN}('activate-new')")==1,"Separate activation failed")
        expect_sqlstate(c,f"SELECT {FN}('activate-new')","42501")
        checks+=4
    with owner.connect() as c:
        require(tuple(c.execute(text(f"""SELECT u.active,v.version FROM public.users u
            JOIN {SCHEMA}.versions v ON v.user_id=u.id WHERE u.id=:id"""),{"id":NEW}).one())==(True,1),
            "Activated identity mismatch")
        require(scalar(c,"SELECT count(*) FROM public.users WHERE id='identity-probe-duplicate'")==0,
                "Duplicate identity leaked")
        checks+=2
    return checks


def run(engine):
    checks = 0
    with engine.connect() as c:
        tx = c.begin()
        try:
            setup(c)

            def state():
                return tuple(c.execute(text(f"""SELECT
                  (SELECT active FROM public.users WHERE id=:target),
                  (SELECT version FROM {SCHEMA}.versions WHERE user_id=:target),
                  (SELECT consumed FROM {SCHEMA}.requests WHERE id='r'),
                  (SELECT count(*) FROM {SCHEMA}.receipts)"""), {"target": TARGET}).one())

            def restricted():
                c.exec_driver_sql(f"SET LOCAL ROLE {ROLE}")

            def reset():
                c.exec_driver_sql("RESET ROLE")

            restricted()
            require(scalar(c, "SELECT current_user") == ROLE, "Wrong restricted role")
            checks += 1
            for stmt in (
                "SELECT * FROM public.users",
                "UPDATE public.users SET active=false WHERE false",
                f"UPDATE {SCHEMA}.authority SET active=true WHERE false",
                f"UPDATE {SCHEMA}.requests SET consumed=false WHERE false",
                f"INSERT INTO {SCHEMA}.receipts VALUES ('x','x','x',0)",
                f"DELETE FROM {SCHEMA}.receipts WHERE false",
                f"TRUNCATE {SCHEMA}.receipts",
                f"SELECT {FN}('unknown')",
            ):
                expect_sqlstate(c, stmt, "42501")
                checks += 1
            reset()
            for sql in (
                f"UPDATE public.users SET active=false WHERE id='{B}'",
                f"UPDATE {SCHEMA}.authority SET active=false WHERE user_id='{A}'",
                f"UPDATE {SCHEMA}.requests SET approval_digest='forged' WHERE id='r'",
                f"UPDATE {SCHEMA}.requests SET expires=0 WHERE id='r'",
                f"UPDATE {SCHEMA}.versions SET version=4 WHERE user_id='{TARGET}'",
            ):
                nested = c.begin_nested()
                c.exec_driver_sql(sql)
                restricted()
                expect_sqlstate(c, f"SELECT {FN}('r')", "42501")
                reset()
                nested.rollback()
                require(state() == (True,3,False,0), "Denied execution changed state")
                checks += 1
            nested = c.begin_nested()
            restricted()
            require(scalar(c, f"SELECT {FN}('r')") == 4, "Execution failed")
            reset()
            require(state() == (False,4,True,1), "Atomic execution mismatch")
            nested.rollback()
            require(state() == (True,3,False,0), "Rollback leaked state")
            checks += 3
            restricted()
            require(scalar(c, f"SELECT {FN}('r')") == 4, "Execution failed")
            expect_sqlstate(c, f"SELECT {FN}('r')", "42501")
            reset()
            require(state() == (False,4,True,1), "Replay changed state")
            checks += 3
        finally:
            tx.rollback()
    with engine.connect() as c:
        identity(c)
        require(scalar(c, "SELECT to_regnamespace(:s) IS NULL", {"s": SCHEMA}), "Probe schema leaked")
        require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname=:r", {"r": ROLE}) == 0, "Probe role leaked")
        require(scalar(c, "SELECT count(*) FROM public.users WHERE organization_id=:org", {"org": ORG}) == 0, "Probe identity leaked")
        checks += 3
    return {"native_identity_execution_checks": checks, "rollback_only": True,
            "restricted_set_role": True, "direct_login_qualified": False,
            "production_authorized": False}


def run_direct(owner):
    """Same synthetic function, actual LOGIN and concurrent committed attempts."""
    pw = token_hex(32)
    restricted = None
    installed = False
    checks = 0
    try:
        with owner.begin() as c:
            setup(c)
            setup_enrollment(c)
            c.exec_driver_sql(f"ALTER ROLE {ROLE} LOGIN PASSWORD '{pw}'")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {ROLE}")
        installed = True
        restricted = create_engine(owner.url.set(username=ROLE, password=pw),
                                   poolclass=NullPool, hide_parameters=True)
        with restricted.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())
                    == ("aranya_lab",ROLE,ROLE), "Wrong restricted login")
            checks += 1
            for stmt in (
                "SELECT * FROM public.users",
                "UPDATE public.users SET active=false WHERE false",
                "INSERT INTO public.users SELECT * FROM public.users WHERE false",
                "DELETE FROM public.users WHERE false",
                "SET ROLE aranya_lab",
                f"SELECT * FROM {SCHEMA}.requests",
                f"UPDATE {SCHEMA}.requests SET consumed=false WHERE false",
                f"UPDATE {SCHEMA}.authority SET active=true WHERE false",
                f"UPDATE {SCHEMA}.versions SET version=0 WHERE false",
                f"INSERT INTO {SCHEMA}.receipts VALUES ('x','x','x',0)",
                f"UPDATE {SCHEMA}.receipts SET version=0 WHERE false",
                f"DELETE FROM {SCHEMA}.receipts WHERE false",
                f"TRUNCATE {SCHEMA}.receipts",
                f"SELECT {FN}('unknown')",
            ):
                expect_sqlstate(c,stmt,"42501")
                checks += 1
        # Synthetic issuer held only by the lab harness; verifier receives public keys.
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from .commercial_identity_token import verify, verification_keys, ISSUER, AUDIENCE
        from .department_token import KEY_ID
        signing_key = Ed25519PrivateKey.generate()
        trust = verification_keys(signing_key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
        def token(epoch, **overrides):
            now = int(time.time())
            claims = {"sub":TARGET,"org":ORG,"role":"PRODUCER","epoch":epoch,
                      "iss":ISSUER,"aud":AUDIENCE,"iat":now,"exp":now+120}
            claims.update(overrides)
            return jwt.encode(claims,signing_key,algorithm="EdDSA",headers={"kid":KEY_ID})
        def accepted(encoded):
            try:
                claims = verify(encoded,trust)
            except (jwt.InvalidTokenError,ValueError,TypeError,OverflowError):
                return False
            with restricted.connect() as c:
                return scalar(c,f"SELECT {SESSION_FN}(:id,:org,:role,:epoch)",
                    {"id":claims["sub"],"org":claims["org"],"role":claims["role"],"epoch":claims["epoch"]})
        old = token(3)
        require(accepted(old),"Initial token rejected")
        session_checks = 1
        for invalid in (token(2),token(4),token(True),token(3,org="foreign"),
                        token(3,role="ADMIN"),token(3,aud="foreign"),token(3,exp=1)):
            require(not accepted(invalid),"Invalid token accepted")
            session_checks += 1
        barrier = Barrier(2,timeout=10)

        def execute():
            try:
                with restricted.begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(scalar(c,f"SELECT {FN}('r')")==4,"Wrong version")
                return "committed"
            except DBAPIError as exc:
                if getattr(exc.orig,"sqlstate",None) != "42501":
                    raise
                return "denied"

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(execute) for _ in range(2)]
            outcomes = sorted(t.result(timeout=30) for t in tasks)
        require(outcomes==["committed","denied"],"Duplicate execution or failed commit")
        checks += 2
        with owner.connect() as c:
            identity(c)
            require(tuple(c.execute(text(f"""SELECT
              (SELECT active FROM public.users WHERE id=:target),
              (SELECT version FROM {SCHEMA}.versions WHERE user_id=:target),
              (SELECT consumed FROM {SCHEMA}.requests WHERE id='r'),
              (SELECT count(*) FROM {SCHEMA}.receipts)"""),{"target":TARGET}).one())
              == (False,4,True,1),"Committed identity state mismatch")
            checks += 1
        with restricted.begin() as c:
            expect_sqlstate(c,f"SELECT {FN}('r')","42501")
            checks += 1
        require(not accepted(old),"Revoked old token accepted")
        require(not accepted(token(4)),"Inactive account token accepted")
        session_checks += 2
        with restricted.begin() as c:
            require(scalar(c,f"SELECT {FN}('activate')")==5,"Activation failed")
        require(not accepted(old),"Old token resurrected")
        require(not accepted(token(4)),"Revocation epoch token resurrected")
        require(accepted(token(5)),"New active epoch token rejected")
        session_checks += 3
        with owner.connect() as c:
            require(scalar(c,f"SELECT count(*) FROM {SCHEMA}.receipts")==2,"Activation receipt missing")
            session_checks += 1
        enrollment_checks=qualify_enrollment(owner,restricted)
    finally:
        if restricted is not None:
            restricted.dispose()
        if installed:
            with owner.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP SCHEMA {SCHEMA} CASCADE")
                c.execute(text("DELETE FROM public.users WHERE organization_id=:org"),{"org":ORG})
                c.execute(text("DELETE FROM public.organizations WHERE id=:org"),{"org":ORG})
                c.exec_driver_sql(f"DROP OWNED BY {ROLE}")
                c.exec_driver_sql(f"DROP ROLE {ROLE}")
    with owner.connect() as c:
        identity(c)
        require(scalar(c,"SELECT to_regnamespace(:s) IS NULL",{"s":SCHEMA}),"Probe schema leaked")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":ROLE})==0,"Probe login leaked")
        require(scalar(c,"SELECT count(*) FROM public.users WHERE organization_id=:org",{"org":ORG})==0,"Probe identities leaked")
        checks += 3
    return {"direct_identity_login_checks":checks,"concurrent_commits":1,
            "concurrent_rejections":1,"production_authorized":False,
            "lab_session_epoch_checks":session_checks,
            "native_enrollment_checks":enrollment_checks,
            "production_session_revocation_qualified":False}


def main():
    from .db import engine, RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql", "Disposable native lab required")
    print(json.dumps(run(engine), sort_keys=True))
    print(json.dumps(run_direct(engine), sort_keys=True))


if __name__ == "__main__":
    main()
