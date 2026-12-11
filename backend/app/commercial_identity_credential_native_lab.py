"""Native PostgreSQL proof-to-session qualification, canonical identity fixture.

Separate restricted issuer service and temporary challenge persistence. Provider
key, signer and subject mapping are synthetic. No production grants, migration,
public challenge endpoint or external identity proofing.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from secrets import token_hex
from threading import Barrier
import time,jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import text,create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError
from .commercial_identity_canonical_probe import DATABASE,SCHEMA,OWNER,ORG,HTTP_ROLE
from .commercial_identity_credential_lab import verify_provider,PROVIDER_ISSUER,PROVIDER_AUDIENCE,PROVIDER_KID,TTL
from .commercial_identity_token import ISSUER,AUDIENCE,verify,verification_keys
from .department_token import KEY_ID,MAX_LIFETIME
from .db_security_probe import require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role
from .commercial_identity_enrollment_native_lab import NEW

ROLE="aranya_credential_exchange_lab"
SUBJECT="synthetic-provider-subject"
CHALLENGE=SCHEMA+".credential_challenges"
SUBJECTS=SCHEMA+".credential_subjects"
CREATE=SCHEMA+".create_credential_challenge"
CONSUME=SCHEMA+".consume_credential_challenge"

def install(c,password,*,fixture_binding=None):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":ROLE})==0,"Issuer role exists")
    c.exec_driver_sql(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {ROLE}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {ROLE}")
    c.exec_driver_sql(f"""CREATE TABLE {SUBJECTS}(subject text PRIMARY KEY,binding text UNIQUE NOT NULL,
        active boolean NOT NULL, CHECK(binding ~ '^[0-9a-f]{{64}}$'))""")
    c.exec_driver_sql(f"""CREATE TABLE {CHALLENGE}(nonce_hash text PRIMARY KEY,
        created_at timestamptz NOT NULL,expires_at timestamptz NOT NULL,consumed_at timestamptz,
        CHECK(nonce_hash ~ '^[0-9a-f]{{64}}$'),CHECK(expires_at>created_at),
        CHECK(consumed_at IS NULL OR consumed_at>=created_at))""")
    for table in (SUBJECTS,CHALLENGE):
        c.exec_driver_sql(f"REVOKE ALL ON {table} FROM PUBLIC")
        c.exec_driver_sql(f"ALTER TABLE {table} OWNER TO {OWNER}")
    if fixture_binding is None:
        c.execute(text(f"""INSERT INTO {SUBJECTS} SELECT :subject,binding,true
            FROM public.commercial_identity_bindings WHERE user_id=:id"""),{"subject":SUBJECT,"id":NEW})
    else:
        # Synthetic provider registration can precede enrollment. Consumption
        # still requires the canonical active account, binding and proof.
        c.execute(text(f"INSERT INTO {SUBJECTS} VALUES (:subject,:binding,true)"),
                  {"subject":SUBJECT,"binding":fixture_binding})
    require(scalar(c,f"SELECT count(*) FROM {SUBJECTS}")==1,"Enrolled subject missing")
    # Narrow privilege for FOR SHARE on immutable binding rows. Trigger blocks writes.
    c.exec_driver_sql(f"GRANT UPDATE(bound_at) ON public.commercial_identity_bindings TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {CREATE}(p_hash text) RETURNS bigint
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $challenge$
      DECLARE expires timestamptz;
      BEGIN
        IF session_user<>'{ROLE}' OR p_hash IS NULL OR p_hash !~ '^[0-9a-f]{{64}}$'
          THEN RAISE EXCEPTION 'Challenge denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended('credential-challenge-capacity',3));
        IF (SELECT count(*) FROM {CHALLENGE})>=128
          THEN RAISE EXCEPTION 'Challenge capacity reached' USING ERRCODE='42501'; END IF;
        expires:=date_trunc('second',clock_timestamp())+interval '120 seconds';
        INSERT INTO {CHALLENGE} VALUES(p_hash,clock_timestamp(),expires,NULL);
        RETURN extract(epoch FROM expires)::bigint;
      END $challenge$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {CONSUME}(p_hash text,p_subject text,p_binding text,p_assertion_exp bigint)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $credential$
      DECLARE q record; account record; proof_id text;
      BEGIN
        IF session_user<>'{ROLE}' OR p_hash IS NULL OR p_subject IS NULL OR p_binding IS NULL
          OR p_assertion_exp IS NULL OR p_assertion_exp<=extract(epoch FROM clock_timestamp())
          THEN RAISE EXCEPTION 'Exchange denied' USING ERRCODE='42501'; END IF;
        SELECT * INTO q FROM {CHALLENGE} WHERE nonce_hash=p_hash FOR UPDATE;
        IF NOT FOUND OR q.consumed_at IS NOT NULL OR q.expires_at<=clock_timestamp()
          THEN RAISE EXCEPTION 'Challenge denied' USING ERRCODE='42501'; END IF;
        PERFORM subject FROM {SUBJECTS} WHERE subject=p_subject AND binding=p_binding AND active FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Subject denied' USING ERRCODE='42501'; END IF;
        -- Lock user first, consistent with canonical activation/revocation.
        SELECT u.id,u.organization_id,u.role INTO account
          FROM public.users u JOIN public.commercial_identity_bindings b ON b.user_id=u.id
          WHERE b.binding=p_binding AND u.active AND u.organization_id='{ORG}'
          AND u.role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH')
          FOR SHARE OF u;
        IF NOT FOUND THEN RAISE EXCEPTION 'Account denied' USING ERRCODE='42501'; END IF;
        PERFORM id FROM public.organizations WHERE id=account.organization_id AND org_type='COMMERCIAL' FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Organization denied' USING ERRCODE='42501'; END IF;
        SELECT b.request_id INTO proof_id FROM public.commercial_identity_bindings b
          WHERE b.user_id=account.id AND b.binding=p_binding FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Binding denied' USING ERRCODE='42501'; END IF;
        PERFORM p.request_id FROM public.commercial_identity_enrollment_proofs p
          JOIN public.commercial_identity_requests r ON r.id=p.request_id
          JOIN public.commercial_identity_execution_receipts x ON x.request_id=r.id
          WHERE p.request_id=proof_id AND p.binding=p_binding AND NOT p.revoked
            AND p.verified_at<=clock_timestamp() AND p.valid_until>clock_timestamp()
            AND r.action='INVITE' AND r.target_id=account.id AND r.identity_binding=p_binding
            AND x.target_id=account.id AND x.after_epoch=0 AND x.before_epoch IS NULL
          FOR SHARE OF p;
        IF NOT FOUND THEN RAISE EXCEPTION 'Current proof required' USING ERRCODE='42501'; END IF;
        SELECT u.id,u.organization_id,u.role,e.epoch INTO account
          FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id
          WHERE u.id=account.id AND u.active FOR SHARE OF e;
        IF NOT FOUND OR p_assertion_exp<=extract(epoch FROM clock_timestamp()) OR q.expires_at<=clock_timestamp()
          THEN RAISE EXCEPTION 'Current exchange required' USING ERRCODE='42501'; END IF;
        UPDATE {CHALLENGE} SET consumed_at=clock_timestamp() WHERE nonce_hash=p_hash AND consumed_at IS NULL;
        IF NOT FOUND THEN RAISE EXCEPTION 'Challenge consumed' USING ERRCODE='42501'; END IF;
        RETURN jsonb_build_object('sub',account.id,'org',account.organization_id,'role',account.role,'epoch',account.epoch);
      END $credential$""")
    for fn,sig in ((CREATE,"text"),(CONSUME,"text,text,text,bigint")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {ROLE}")

def qualify(admin):
    password=token_hex(32)
    with admin.begin() as c:
        install(c,password)
        binding=scalar(c,f"SELECT binding FROM {SUBJECTS} WHERE subject=:s",{"s":SUBJECT})
    engine=create_engine(admin.url.set(username=ROLE,password=password),poolclass=NullPool,hide_parameters=True)
    provider=Ed25519PrivateKey.generate();signer=Ed25519PrivateKey.generate()
    trust=verification_keys(signer.public_key().public_bytes_raw().hex())
    checks=0
    def nonce_hash(nonce):return sha256(nonce.encode()).hexdigest()
    def challenge():
        nonce=token_hex(32)
        with engine.begin() as c:
            scalar(c,f"SELECT {CREATE}(:h)",{"h":nonce_hash(nonce)})
        return nonce
    def assertion(nonce,**changes):
        now=int(time.time())
        claims=dict(iss=PROVIDER_ISSUER,aud=PROVIDER_AUDIENCE,sub=SUBJECT,binding=binding,nonce=nonce,iat=now,exp=now+TTL,purpose="SESSION_EXCHANGE")
        claims.update(changes)
        return jwt.encode(claims,provider,algorithm="EdDSA",headers={"kid":PROVIDER_KID})
    def exchange(proof,*,rollback=False):
        claims=verify_provider(proof,provider.public_key(),now=int(time.time()))
        with engine.connect() as c:
            tx=c.begin()
            try:
                require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,ROLE,ROLE),"Wrong issuer login")
                account=c.execute(text(f"SELECT {CONSUME}(:h,:s,:b,:exp)"),
                    {"h":nonce_hash(claims["nonce"]),"s":claims["sub"],"b":claims["binding"],"exp":claims["exp"]}).scalar_one()
                now=int(time.time())
                token=jwt.encode(dict(**account,iat=now,exp=now+MAX_LIFETIME,iss=ISSUER,aud=AUDIENCE),signer,algorithm="EdDSA",headers={"kid":KEY_ID})
                if rollback:tx.rollback();return None
                tx.commit()
                return token
            except Exception:
                tx.rollback();raise
    def denied(proof):
        try:exchange(proof)
        except DBAPIError as exc:require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected exchange failure")
        else:raise RuntimeError("Forbidden credential issued")
    def mutate(sql,params):
        with admin.begin() as c:c.execute(text(sql),params)
    try:
        with engine.begin() as c:
            check_runtime_role(c)
            for sql in (f"SELECT * FROM {CHALLENGE}",f"UPDATE {CHALLENGE} SET consumed_at=NULL WHERE false",
                f"SELECT * FROM {SUBJECTS}",f"UPDATE {SUBJECTS} SET active=true WHERE false",
                "SELECT * FROM public.commercial_identity_bindings","UPDATE public.users SET active=true WHERE false",
                f"SET ROLE {OWNER}",f"SET ROLE {HTTP_ROLE}"):
                expect_sqlstate(c,sql,"42501");checks+=1
        n=challenge();p=assertion(n)
        denied(assertion(n,sub="other"));checks+=1
        denied(assertion(n,binding="b"*64));checks+=1
        denied(assertion(token_hex(32)));checks+=1
        mutate(f"UPDATE {SUBJECTS} SET active=false WHERE subject=:s",{"s":SUBJECT})
        denied(p);checks+=1
        mutate(f"UPDATE {SUBJECTS} SET active=true WHERE subject=:s",{"s":SUBJECT})
        mutate("UPDATE public.users SET active=false WHERE id=:id",{"id":NEW})
        denied(p);checks+=1
        mutate("UPDATE public.users SET active=true WHERE id=:id",{"id":NEW})
        mutate("UPDATE public.commercial_identity_enrollment_proofs SET revoked=true WHERE binding=:b",{"b":binding})
        denied(p);checks+=1
        mutate("UPDATE public.commercial_identity_enrollment_proofs SET revoked=false WHERE binding=:b",{"b":binding})
        exchange(p,rollback=True)
        with admin.connect() as c:
            require(scalar(c,f"SELECT consumed_at IS NULL FROM {CHALLENGE} WHERE nonce_hash=:h",{"h":nonce_hash(n)}),"Rollback consumed challenge");checks+=1
        claims=verify(exchange(p),trust)
        require((claims["sub"],claims["org"],claims["role"],claims["epoch"])==(NEW,ORG,"PRODUCER",1),"Canonical session mismatch");checks+=1
        denied(p);checks+=1
        n=challenge()
        mutate(f"UPDATE {CHALLENGE} SET created_at=now()-interval '2 minutes',expires_at=now()-interval '1 second' WHERE nonce_hash=:h",{"h":nonce_hash(n)})
        denied(assertion(n));checks+=1
        n=challenge();p=assertion(n);barrier=Barrier(2,timeout=10)
        def submit():
            barrier.wait()
            try:return ("issued",exchange(p))
            except DBAPIError as exc:
                require(getattr(exc.orig,"sqlstate",None)=="42501","Concurrent exchange error")
                return ("denied",None)
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:submit(),range(2)))
        require(sorted(x[0] for x in results)==["denied","issued"],"Replay race failed");checks+=2
        with admin.connect() as c:
            require(scalar(c,f"SELECT count(*) FROM {CHALLENGE} WHERE consumed_at IS NOT NULL")==2,"Unexpected consumption count");checks+=1
        # New process/connection shares the same consumed challenge; no memory fallback.
        denied(p);checks+=1
        from .auth import Principal,Role as AccountRole
        from .commercial_identity import assert_current_commercial_identity
        from fastapi import HTTPException
        issued=next(x[1] for x in results if x[0]=="issued")
        claims=verify(issued,trust)
        principal=Principal(claims["sub"],claims["org"],AccountRole(claims["role"]),claims["epoch"],claims["exp"])
        with admin.connect() as c:assert_current_commercial_identity(c,principal,lock=True)
        checks+=1
        with admin.begin() as c:
            c.execute(text("UPDATE public.users SET active=false WHERE id=:id"),{"id":NEW})
            c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=2 WHERE user_id=:id"),{"id":NEW})
        for active,epoch in ((False,2),(True,3)):
            with admin.begin() as c:
                c.execute(text("UPDATE public.users SET active=:active WHERE id=:id"),{"id":NEW,"active":active})
                c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=:epoch WHERE user_id=:id"),{"id":NEW,"epoch":epoch})
            with admin.connect() as c:
                try:assert_current_commercial_identity(c,principal,lock=True)
                except HTTPException as exc:require(exc.status_code==403,"Wrong session rejection")
                else:raise RuntimeError("Stale session accepted")
            checks+=1
        require(verify(exchange(assertion(challenge())),trust)["epoch"]==3,"New session did not use current epoch");checks+=1
        from .commercial_identity_credential_http_lab import qualify as qualify_http
        http_checks=qualify_http(admin,engine,provider,signer,assertion)
        print({"canonical_credential_http_checks":http_checks,"production_authorized":False},flush=True)
        return checks
    finally:
        engine.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f"DROP FUNCTION {CREATE}(text)")
            c.exec_driver_sql(f"DROP FUNCTION {CONSUME}(text,text,text,bigint)")
            c.exec_driver_sql(f"DROP TABLE {CHALLENGE},{SUBJECTS}")
            c.exec_driver_sql(f"REVOKE UPDATE(bound_at) ON public.commercial_identity_bindings FROM {OWNER}")
            c.exec_driver_sql(f"DROP OWNED BY {ROLE}")
            c.exec_driver_sql(f"DROP ROLE {ROLE}")
