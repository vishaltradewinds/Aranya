"""Actual restricted login and transaction-held fixture identity verification.

No runtime route, production credential or operational write authority. Reuse
the same canonical fixture projection; install and remove only in fresh CI lab.
"""
from secrets import token_hex
import time
import jwt
import sqlalchemy as sa
from sqlalchemy.pool import NullPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .forest_identity_session_lab import install,resolve,check_privileges,guard,ROLE,FN,ORG,TARGET
from .managed_identity_token import trust_snapshot,verify_session,AUDIENCES

LOCK_FN="public.aranya_fixture_fi_lock_resolve"
ISSUER="https://forest-fixture.example.test"


class RestrictedSessionLab:
    def __init__(self,admin):
        self.admin=admin
        self.reader=None
        self.key=Ed25519PrivateKey.generate()
        self.trust=trust_snapshot(ISSUER,"forest",{"fixture":self.key.public_key().public_bytes_raw().hex()})
        self.installed=False

    def __enter__(self):
        password=token_hex(32)
        with self.admin.begin() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM organizations")==1
                    and scalar(c,"SELECT count(*) FROM users")==3
                    and scalar(c,"SELECT count(*) FROM forest_identity_receipts")==1,"Fresh enrolled fixture required")
            install(c)
            require(scalar(c,"SELECT to_regprocedure('public.aranya_fixture_fi_lock_resolve(text,text)') IS NULL"),"Existing lock function")
            # Fixed identifiers, random hexadecimal fixture password, no printed DSN.
            c.exec_driver_sql(f"ALTER ROLE {ROLE} LOGIN PASSWORD '{password}'")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {ROLE}")
            c.exec_driver_sql(f"""CREATE FUNCTION {LOCK_FN}(p_user text,p_org text)
                RETURNS TABLE(user_id text,organization_id text,role text,epoch bigint)
                LANGUAGE plpgsql SECURITY DEFINER VOLATILE SET search_path=pg_catalog
                AS $fi_lock$
                BEGIN
                  IF p_user IS DISTINCT FROM 'synthetic-fi-target' OR p_org IS DISTINCT FROM 'synthetic-fi-org'
                     OR current_setting('transaction_isolation') <> 'read committed' THEN RETURN; END IF;
                  PERFORM 1 FROM public.organizations o WHERE o.id=p_org FOR SHARE;
                  PERFORM 1 FROM public.users u WHERE u.id=p_user AND u.organization_id=p_org FOR SHARE;
                  PERFORM 1 FROM public.forest_identity_epochs e WHERE e.user_id=p_user FOR SHARE;
                  PERFORM 1 FROM public.forest_identity_proofs p JOIN public.forest_identity_epochs e
                    ON e.last_request_id=p.request_id WHERE e.user_id=p_user FOR SHARE OF p;
                  RETURN QUERY SELECT * FROM {FN}(p_user,p_org);
                END; $fi_lock$""")
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {LOCK_FN}(text,text) FROM PUBLIC")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {LOCK_FN}(text,text) TO {ROLE}")
        self.installed=True
        self.reader=sa.create_engine(self.admin.url.set(username=ROLE,password=password),poolclass=NullPool,hide_parameters=True)
        return self

    def __exit__(self,*exc):
        if self.reader is not None:self.reader.dispose()
        if self.installed:
            with self.admin.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP FUNCTION {LOCK_FN}(text,text)")
                c.exec_driver_sql(f"DROP FUNCTION {FN}(text,text)")
                c.exec_driver_sql(f"REVOKE CONNECT ON DATABASE aranya_lab FROM {ROLE}")
                c.exec_driver_sql(f"REVOKE USAGE ON SCHEMA public FROM {ROLE}")
                c.exec_driver_sql(f"DROP ROLE {ROLE}")
            with self.admin.connect() as c:
                identity(c)
                require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":ROLE})==0,"Fixture login retained")
                require(scalar(c,"SELECT to_regprocedure('public.aranya_fixture_fi_lock_resolve(text,text)') IS NULL AND to_regprocedure('public.aranya_fixture_fi_resolve(text,text)') IS NULL"),"Fixture functions retained")

    def token(self,epoch):
        now=int(time.time())
        return jwt.encode(dict(sub=TARGET,org=ORG,role="FOREST_FIELD",domain="forest",
            epoch=epoch,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCES["forest"]),
            self.key,algorithm="EdDSA",headers={"kid":"fixture"})

    def login(self,c):
        guard(c)
        require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==
                ("aranya_lab",ROLE,ROLE),"Actual restricted login required")
        require(scalar(c,"SELECT NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolbypassrls FROM pg_roles WHERE rolname=current_user"),"Elevated fixture login")

    def verify(self,c,token,expected,*,locked=False):
        self.login(c)
        def lookup(u,o,d):
            if not locked:return resolve(c,u,o,d)
            if (u,o,d)!=(TARGET,ORG,"forest"):return None
            from .managed_identity_token import CurrentIdentity
            from .auth import Role
            row=c.execute(sa.text(f"SELECT * FROM {LOCK_FN}(:u,:o)"),dict(u=u,o=o)).mappings().one_or_none()
            return None if row is None else CurrentIdentity(row["user_id"],row["organization_id"],Role(row["role"]),"forest",row["epoch"],True)
        try:principal=verify_session(token,self.trust,lookup)
        except (ValueError,jwt.InvalidTokenError):
            require(expected is None,"Current restricted session denied")
        else:
            require(expected is not None and principal.identity_epoch==expected,"Unexpected restricted session accepted")

    def check(self,token,expected):
        with self.reader.begin() as c:
            self.verify(c,token,expected)

    def qualify_initial(self,token):
        with self.reader.begin() as c:
            self.login(c)
            check_privileges(c)
            expect_sqlstate(c,"SET ROLE aranya_lab","42501")
            expect_sqlstate(c,"CREATE TABLE public.synthetic_fi_forbidden(id integer)","42501")
            self.verify(c,token,0,locked=True)
            # Independent privileged connection cannot acquire the lifecycle's
            # first lock, or change the current proof, during the read transaction.
            with self.admin.begin() as owner:
                identity(owner)
                expect_sqlstate(owner,"SELECT 1 FROM public.organizations WHERE id='synthetic-fi-org' FOR UPDATE NOWAIT","55P03")
                expect_sqlstate(owner,"SELECT 1 FROM public.forest_identity_proofs WHERE request_id='synthetic-fi-race-enroll' FOR UPDATE NOWAIT","55P03")
        # Releasing the reader transaction releases the same organization lock.
        with self.admin.begin() as owner:
            identity(owner)
            require(scalar(owner,"SELECT 1 FROM public.organizations WHERE id='synthetic-fi-org' FOR UPDATE NOWAIT")==1,"Reader lock not released")
