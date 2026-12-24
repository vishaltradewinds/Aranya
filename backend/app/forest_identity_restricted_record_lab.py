"""Restricted DML boundary for trusted synthetic authentication gateway.

NOLOGIN roles invoked with SET LOCAL ROLE by the rollback/committed CI harness.
Definers may insert only one stage's row and consent; no account state writes.
JWT verification stays in the trusted Python gateway. Function parameters are
verifier attestations, not independently verified signatures. Not a service API.
"""
import json
import sqlalchemy as sa
from .db_security_probe import identity,scalar,expect_sqlstate,require
from .forest_identity_session_lab import guard

STAGES=("REQUEST","APPROVE")
ROLES={s:("aranya_fi_record_"+s.lower(),"aranya_fi_definer_"+s.lower()) for s in STAGES}
FUNCTIONS={s:"public.aranya_fixture_fi_record_"+s.lower() for s in STAGES}
TABLES=("organizations","users","forest_identity_authorities","forest_identity_requests",
        "forest_identity_approvals","forest_identity_receipts","forest_identity_bindings",
        "forest_identity_proofs","forest_identity_epochs","forest_identity_consents")

def routine(stage):
    table="forest_identity_requests" if stage=="REQUEST" else "forest_identity_approvals"
    actor="synthetic-fi-hq-a" if stage=="REQUEST" else "synthetic-fi-hq-b"
    rid="q.id" if stage=="REQUEST" else "q.request_id"
    stage_checks=("""
      OR q.initiator_id<>v.actor_id OR q.initiator_authority_id<>v.authority_id
      OR q.authority_function<>'REQUEST' OR v.approval_request_id IS NOT NULL
      OR q.created_at>v.recorded_at OR q.expires_at<=t
      OR q.created_at<t-120 OR q.binding_sha256 !~ '^[0-9a-f]{64}$'
    """ if stage=="REQUEST" else """
      OR q.approver_id<>v.actor_id OR q.authority_id<>v.authority_id
      OR q.authority_function<>'APPROVE' OR v.approval_request_id IS DISTINCT FROM q.request_id
      OR q.approved_at<>v.recorded_at
      OR NOT EXISTS (SELECT 1 FROM public.forest_identity_requests r
          JOIN public.forest_identity_consents prior ON prior.request_id=r.id AND prior.stage='REQUEST'
          WHERE r.id=q.request_id AND r.request_digest=q.request_digest AND r.expires_at>t
            AND prior.actor_id=q.initiator_id AND prior.actor_id<>v.actor_id
            AND prior.recorded_at<=v.recorded_at)
    """)
    digest_check="""obj:=jsonb_build_object('contract','ARANYA-FOREST-IDENTITY-LIFECYCLE/1','request_id',q.id,'organization_id',q.organization_id,'target_id',q.target_id,'target_role',q.target_role,'initiator_id',q.initiator_id,'initiator_authority_id',q.initiator_authority_id,'action',q.action,'expected_epoch',q.expected_epoch,'binding_sha256',q.binding_sha256,'created_at',q.created_at,'expires_at',q.expires_at); SELECT encode(sha256(convert_to('{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}','UTF8')),'hex') INTO h FROM jsonb_each(obj); IF h IS DISTINCT FROM q.request_digest THEN RAISE EXCEPTION 'Digest denied' USING ERRCODE='42501'; END IF;""" if stage=="REQUEST" else ""
    # Explicit PostgreSQL composite types avoid DBAPI percent placeholders.
    return f"""DECLARE q public.{table}; v public.forest_identity_consents;
      t bigint; h text; obj jsonb;
    BEGIN
      SELECT * INTO q FROM jsonb_populate_record(NULL::public.{table},p_row);
      SELECT * INTO v FROM jsonb_populate_record(NULL::public.forest_identity_consents,p_consent);
      t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
      IF v.stage IS DISTINCT FROM '{stage}' OR v.actor_id IS DISTINCT FROM '{actor}'
        OR v.organization_id IS DISTINCT FROM 'synthetic-fi-org'
        OR v.target_id IS DISTINCT FROM 'synthetic-fi-target'
        OR v.target_role IS DISTINCT FROM 'FOREST_FIELD'
        OR v.request_id IS DISTINCT FROM {rid}
        OR v.request_id !~ '^synthetic-fi-auth-[a-z0-9-]+$'
        OR q.organization_id IS DISTINCT FROM v.organization_id
        OR q.target_id IS DISTINCT FROM v.target_id
        OR q.target_role IS DISTINCT FROM v.target_role
        OR q.action IS DISTINCT FROM v.action
        OR q.request_digest IS DISTINCT FROM v.request_digest
        OR q.initiator_id IS DISTINCT FROM 'synthetic-fi-hq-a'
        OR v.recorded_at>t OR v.recorded_at<t-5 OR v.session_expires<=t
        OR v.issuer IS DISTINCT FROM 'https://forest-record-fixture.example.test'
        OR v.key_id IS DISTINCT FROM 'fixture'
        OR NOT EXISTS(SELECT 1 FROM public.organizations o
           WHERE o.id=v.organization_id AND o.org_type='FOREST_DEPARTMENT')
        {stage_checks}
      THEN RAISE EXCEPTION 'Recording denied' USING ERRCODE='42501'; END IF;
      {digest_check}
      INSERT INTO public.{table} SELECT q.*;
      INSERT INTO public.forest_identity_consents SELECT v.*;
      RETURN v.request_id;
    END;"""

def install(c):
    guard(c);identity(c)
    require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0033_forest_identity_consent","Wrong revision")
    for stage in STAGES:
        caller,owner=ROLES[stage];fn=FUNCTIONS[stage]
        for role in (caller,owner):
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Existing recording role")
            c.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        # Trigger reads canonical linkage; no UPDATE or DELETE grants needed.
        c.exec_driver_sql("GRANT SELECT ON "+",".join("public."+t for t in TABLES)+f" TO {owner}")
        target="forest_identity_requests" if stage=="REQUEST" else "forest_identity_approvals"
        c.exec_driver_sql(f"GRANT INSERT ON public.{target},public.forest_identity_consents TO {owner}")
        c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {owner}")
        c.exec_driver_sql(f"""CREATE FUNCTION {fn}(p_row jsonb,p_consent jsonb) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog
          AS $fi_record$ {routine(stage)} $fi_record$""")
        c.exec_driver_sql(f"ALTER FUNCTION {fn}(jsonb,jsonb) OWNER TO {owner}")
        c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {owner}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}(jsonb,jsonb) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}(jsonb,jsonb) TO {caller}")

def persist(c,stage,row,consent):
    guard(c);identity(c)
    caller,_=ROLES[stage];fn=FUNCTIONS[stage]
    # On database failure, rollback of this savepoint also restores role.
    with c.begin_nested():
        c.exec_driver_sql(f"SET LOCAL ROLE {caller}")
        require(scalar(c,"SELECT current_user")==caller,"Restricted recorder required")
        rid=scalar(c,f"SELECT {fn}(CAST(:r AS jsonb),CAST(:v AS jsonb))",
                   {"r":json.dumps(row),"v":json.dumps(consent)})
        c.exec_driver_sql("RESET ROLE")
    require(rid==consent["request_id"],"Recording result mismatch")
    return rid

def qualify_permissions(c):
    guard(c);identity(c)
    checks=0
    for stage in STAGES:
        caller,owner=ROLES[stage]
        other=FUNCTIONS["APPROVE" if stage=="REQUEST" else "REQUEST"]
        with c.begin_nested():
            c.exec_driver_sql(f"SET LOCAL ROLE {caller}")
            for t in TABLES:
                for stmt in (f"SELECT * FROM public.{t}",f"DELETE FROM public.{t} WHERE false"):
                    expect_sqlstate(c,stmt,"42501");checks+=1
            for stmt in ("UPDATE public.users SET active=false WHERE false",
                         "UPDATE public.forest_identity_epochs SET epoch=0 WHERE false",
                         "INSERT INTO public.forest_identity_receipts DEFAULT VALUES",
                         "INSERT INTO public.forest_identity_consents DEFAULT VALUES",
                         "INSERT INTO public.forest_identity_requests DEFAULT VALUES",
                         "INSERT INTO public.forest_identity_approvals DEFAULT VALUES",
                         f"SELECT {other}('{{}}'::jsonb,'{{}}'::jsonb)",
                         f"SELECT {FUNCTIONS[stage]}('{{}}'::jsonb,'{{}}'::jsonb)"):
                expect_sqlstate(c,stmt,"42501");checks+=1
            c.exec_driver_sql("RESET ROLE")
        # Definer role is also incapable of direct identity mutation.
        with c.begin_nested():
            c.exec_driver_sql(f"SET LOCAL ROLE {owner}")
            for stmt in ("UPDATE public.users SET active=false WHERE false",
                         "UPDATE public.forest_identity_epochs SET epoch=0 WHERE false",
                         "INSERT INTO public.forest_identity_receipts DEFAULT VALUES"):
                expect_sqlstate(c,stmt,"42501");checks+=1
            c.exec_driver_sql("RESET ROLE")
    return checks

def remove(c):
    guard(c);identity(c)
    for stage in STAGES:
        c.exec_driver_sql(f"DROP FUNCTION {FUNCTIONS[stage]}(jsonb,jsonb)")
        for role in ROLES[stage]:
            c.exec_driver_sql(f"DROP OWNED BY {role}")
            c.exec_driver_sql(f"DROP ROLE {role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Role retained")
