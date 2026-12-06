"""Rollback-only PostgreSQL 16 identity execution/privilege probe.

Pre-authorized synthetic fixtures only. No production grants, migration,
issuer, live endpoint, or actual restricted LOGIN qualification.
"""
import json
from sqlalchemy import text
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .commercial_identity_lifecycle import Request, Action

SCHEMA = "aranya_identity_probe"
ROLE = "aranya_probe_identity_exec"
ORG = "identity-probe-org"
A, B, TARGET = "identity-probe-a", "identity-probe-b", "identity-probe-target"
FN = SCHEMA + ".execute_transition"


def run(engine):
    checks = 0
    with engine.connect() as c:
        tx = c.begin()
        try:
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
                expires bigint NOT NULL, consumed boolean NOT NULL DEFAULT false,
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
            c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text) RETURNS integer
                LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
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
                  UPDATE public.users SET active=false WHERE id=q.target AND organization_id=q.org AND active
                    AND role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','COMPLIANCE','RESEARCH');
                  IF NOT FOUND THEN RAISE EXCEPTION 'Invalid target' USING ERRCODE='42501'; END IF;
                  UPDATE {SCHEMA}.requests SET consumed=true WHERE id=p_id;
                  INSERT INTO {SCHEMA}.receipts VALUES (p_id,q.digest,q.target,q.expected+1);
                  RETURN q.expected+1;
                END $$""")
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA}, public TO {ROLE}")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {ROLE}")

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


def main():
    from .db import engine, RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql", "Disposable native lab required")
    print(json.dumps(run(engine), sort_keys=True))


if __name__ == "__main__":
    main()
