"""Single-request restricted forest revocation qualification, not a general executor.

Independent SQL check of the existing Python lifecycle policy for the fixed
synthetic final revocation only. All fixture roles/routines are removed before
recovery. No mounted API, real account, user authentication or statutory power.
"""
from secrets import token_hex
import sqlalchemy as sa
from sqlalchemy.pool import NullPool
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .forest_identity_session_lab import guard
from .forest_identity_executor_lab import execute

OWNER="aranya_fixture_fi_write_owner"
WRITER="aranya_fixture_fi_writer"
FN="public.aranya_fixture_fi_revoke"
RID="synthetic-fi-recovery-revoke"
TABLES=("organizations","users","forest_identity_authorities","forest_identity_requests",
        "forest_identity_approvals","forest_identity_receipts","forest_identity_bindings",
        "forest_identity_proofs","forest_identity_epochs")
READ=",".join("public."+t for t in TABLES if t!="forest_identity_proofs")

# The JSON values here have only ASCII fixture IDs, role names, lowercase hex,
# booleans, null and integer values. Sorting keys under C collation and joining
# compact JSON values reproduces the pure Python digest contract for this scope.
SQL="""
DECLARE q record; a record; v record; b record; t bigint; h text; result_hash text;
        obj jsonb; n bigint;
BEGIN
  IF session_user<>'aranya_fixture_fi_writer'
     OR p_id IS DISTINCT FROM 'synthetic-fi-recovery-revoke'
     OR current_setting('transaction_isolation')<>'read committed'
    THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  PERFORM 1 FROM public.organizations WHERE id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  SELECT * INTO q FROM public.forest_identity_requests WHERE id=p_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  SELECT * INTO a FROM public.forest_identity_approvals WHERE request_id=p_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  IF q.organization_id<>'synthetic-fi-org' OR q.target_id<>'synthetic-fi-target'
     OR q.initiator_id<>'synthetic-fi-hq-a' OR q.target_role<>'FOREST_FIELD'
     OR q.initiator_authority_id<>p_id||'-a' OR a.authority_id<>p_id||'-b'
     OR a.approver_id<>'synthetic-fi-hq-b' OR q.action<>'REVOKE'
     OR q.expected_epoch IS DISTINCT FROM 2::bigint OR q.binding_sha256 !~ '^[0-9a-f]{64}$'
     OR a.request_digest<>q.request_digest OR a.authority_id=q.initiator_authority_id
    THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  PERFORM id FROM public.users WHERE id IN (q.target_id,q.initiator_id,a.approver_id)
    ORDER BY id FOR UPDATE;
  IF (SELECT count(*) FROM public.users u WHERE organization_id=q.organization_id AND active
      AND ((id=q.target_id AND role=q.target_role) OR
           (id IN (q.initiator_id,a.approver_id) AND role='FOREST_HEADQUARTERS')))<>3
    THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  PERFORM id FROM public.forest_identity_authorities WHERE id IN (q.initiator_authority_id,a.authority_id)
    ORDER BY id FOR UPDATE;
  SELECT * INTO v FROM public.forest_identity_epochs WHERE user_id=q.target_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  SELECT * INTO b FROM public.forest_identity_bindings WHERE user_id=q.target_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
  IF NOT (q.created_at<=a.approved_at AND a.approved_at<=t AND t<q.expires_at AND q.expires_at-q.created_at<=900)
     OR (SELECT count(*) FROM public.forest_identity_authorities d WHERE d.organization_id=q.organization_id
          AND d.action=q.action AND d.target_role=q.target_role AND d.active AND d.valid_until>t
          AND d.delegation_evidence_sha256 ~ '^[0-9a-f]{64}$'
          AND ((d.id=q.initiator_authority_id AND d.actor_id=q.initiator_id AND d.function='REQUEST' AND d.valid_from<=q.created_at)
            OR (d.id=a.authority_id AND d.actor_id=a.approver_id AND d.function='APPROVE' AND d.valid_from<=a.approved_at)))<>2
     OR v.epoch<>2 OR v.binding_sha256<>q.binding_sha256 OR b.binding_sha256<>q.binding_sha256
     OR EXISTS(SELECT 1 FROM public.forest_identity_receipts WHERE request_id=p_id)
     OR (SELECT count(*) FROM public.forest_identity_receipts WHERE target_id=q.target_id)<>3
     OR (SELECT max(after_epoch) FROM public.forest_identity_receipts WHERE target_id=q.target_id)<>2
     OR NOT EXISTS(SELECT 1 FROM public.forest_identity_receipts x
          WHERE x.request_id=v.last_request_id AND x.target_id=q.target_id AND x.after_epoch=2 AND x.action='REACTIVATE')
    THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  obj:=jsonb_build_object('contract','ARANYA-FOREST-IDENTITY-LIFECYCLE/1',
    'request_id',q.id,'organization_id',q.organization_id,'target_id',q.target_id,'target_role',q.target_role,
    'initiator_id',q.initiator_id,'initiator_authority_id',q.initiator_authority_id,'action',q.action,
    'expected_epoch',q.expected_epoch,'binding_sha256',q.binding_sha256,'created_at',q.created_at,'expires_at',q.expires_at);
  SELECT encode(sha256(convert_to('{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}','UTF8')),'hex')
    INTO h FROM jsonb_each(obj);
  IF h<>q.request_digest THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
  obj:=jsonb_build_object('contract','ARANYA-FOREST-IDENTITY-PLAN/1','request_digest',h,
    'target_id',q.target_id,'organization_id',q.organization_id,'role',q.target_role,'expected_epoch',2,'next_epoch',3,
    'active',false,'binding_sha256',q.binding_sha256,'invalidate_prior_sessions',true,'simulated',true,
    'execution_authorized',false,'statutory_authority_verified',false,'grants_changed',false,'token_issued',false);
  SELECT encode(sha256(convert_to('{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}','UTF8')),'hex')
    INTO result_hash FROM jsonb_each(obj);
  INSERT INTO public.forest_identity_receipts(request_id,target_id,action,request_digest,result_digest,before_epoch,after_epoch,executed_at)
    VALUES(p_id,q.target_id,'REVOKE',h,result_hash,2,3,t);
  UPDATE public.forest_identity_epochs SET epoch=3,last_request_id=p_id WHERE user_id=q.target_id AND epoch=2;
  GET DIAGNOSTICS n=ROW_COUNT;
  IF n<>1 THEN RAISE EXCEPTION 'Conflict' USING ERRCODE='42501'; END IF;
  UPDATE public.users SET active=false WHERE id=q.target_id AND organization_id=q.organization_id AND role=q.target_role AND active;
  GET DIAGNOSTICS n=ROW_COUNT;
  IF n<>1 THEN RAISE EXCEPTION 'Conflict' USING ERRCODE='42501'; END IF;
  RETURN 3;
END;
"""

def qualify(admin,rid,authority):
    require(rid==RID and authority==RID+"-b","Wrong recovery request")
    # Independently derive expected receipt via existing executor, then roll back.
    with admin.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            expected=execute(c,rid)["result_digest"]
        finally:
            tx.rollback()
    password=token_hex(32)
    reader=None
    installed=False
    try:
        with admin.begin() as c:
            guard(c);identity(c)
            require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==3,"Wrong fixture history")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:w)",{"o":OWNER,"w":WRITER})==0,"Existing fixture roles")
            for name in (OWNER,WRITER):
                c.exec_driver_sql(f"CREATE ROLE {name} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
                c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {name}")
            c.exec_driver_sql(f"ALTER ROLE {WRITER} LOGIN PASSWORD '{password}'")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {WRITER}")
            c.exec_driver_sql(f"GRANT SELECT ON {READ} TO {OWNER}")
            # PostgreSQL row locks require UPDATE on at least one column.
            for table,col in (("organizations","name"),("users","active"),("forest_identity_authorities","active"),("forest_identity_epochs","epoch")):
                c.exec_driver_sql(f"GRANT UPDATE({col}) ON public.{table} TO {OWNER}")
            c.exec_driver_sql(f"GRANT UPDATE(last_request_id) ON public.forest_identity_epochs TO {OWNER}")
            c.exec_driver_sql(f"GRANT INSERT ON public.forest_identity_receipts TO {OWNER}")
            c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {OWNER}")
            c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text) RETURNS bigint
              LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fi_revoke$ {SQL} $fi_revoke$""")
            c.exec_driver_sql(f"ALTER FUNCTION {FN}(text) OWNER TO {OWNER}")
            c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {OWNER}")
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {WRITER}")
            require(scalar(c,"SELECT NOT rolsuper AND NOT rolcanlogin AND NOT rolbypassrls FROM pg_roles WHERE rolname=:o",{"o":OWNER}),"Invalid definer")
        installed=True
        reader=sa.create_engine(admin.url.set(username=WRITER,password=password),poolclass=NullPool,hide_parameters=True)
        def login(c):
            require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==
                    ("aranya_lab",WRITER,WRITER),"Actual writer login required")
        def call(c):
            return scalar(c,f"SELECT {FN}(:id)",{"id":rid})
        def denied():
            with reader.begin() as c:
                login(c);expect_sqlstate(c,f"SELECT {FN}('{RID}')","42501")
        def state(epoch,active,count):
            with admin.connect() as c:
                identity(c)
                row=c.execute(sa.text("SELECT e.epoch,u.active FROM public.forest_identity_epochs e JOIN public.users u ON u.id=e.user_id WHERE u.id='synthetic-fi-target'")).one()
                require(tuple(row)==(epoch,active) and scalar(c,"SELECT count(*) FROM forest_identity_receipts")==count,"Unexpected writer state")
        with reader.begin() as c:
            login(c)
            for table in TABLES:
                expect_sqlstate(c,f"SELECT * FROM public.{table}","42501")
                expect_sqlstate(c,f"DELETE FROM public.{table} WHERE false","42501")
            expect_sqlstate(c,"SET ROLE "+OWNER,"42501")
            expect_sqlstate(c,"UPDATE public.users SET active=true WHERE false","42501")
            expect_sqlstate(c,f"SELECT {FN}('other')","42501")
        with admin.begin() as c:
            identity(c)
            c.execute(sa.text("UPDATE forest_identity_authorities SET active=false WHERE id=:id"),{"id":authority})
        denied();state(2,True,3)
        with admin.begin() as c:
            identity(c)
            c.execute(sa.text("UPDATE forest_identity_authorities SET active=true WHERE id=:id"),{"id":authority})
        with reader.connect() as c:
            tx=c.begin()
            try:
                login(c);require(call(c)==3,"Rollback writer failed")
            finally:tx.rollback()
        state(2,True,3)
        with reader.begin() as c:
            login(c);require(call(c)==3,"Restricted writer failed")
        state(3,False,4)
        denied();state(3,False,4)
        with admin.connect() as c:
            identity(c)
            require(scalar(c,"SELECT result_digest FROM forest_identity_receipts WHERE request_id=:id",{"id":rid})==expected,"SQL/Python result digest mismatch")
        return dict(restricted_writer_denials=23,writer_rollback_verified=True,writer_digest_parity=True,restricted_final_revocation=True)
    finally:
        if reader is not None:reader.dispose()
        if installed:
            with admin.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP FUNCTION {FN}(text)")
                for name in (OWNER,WRITER):
                    c.exec_driver_sql(f"DROP OWNED BY {name}")
                    c.exec_driver_sql(f"DROP ROLE {name}")
            with admin.connect() as c:
                identity(c)
                require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:w)",{"o":OWNER,"w":WRITER})==0,"Fixture roles retained")
                require(scalar(c,"SELECT to_regprocedure('public.aranya_fixture_fi_revoke(text)') IS NULL"),"Fixture function retained")
