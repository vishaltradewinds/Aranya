"""Disposable native dual-authority policy lifecycle qualification.

Reuses the existing signed measured-handover, source policy, event and scoped
snapshot views and event receipt columns. Separate database identities,
but fixture keys and attester are controlled by the lab. No production
enrollment or permanent authority registry.
"""
import json
from secrets import token_hex
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy.exc import DBAPIError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from .commercial_source_event_probe import POLICY,EVENT,prepare_fixture,setup
from .commercial_source_authority_probe import RELY,ADMIN,SCHEMA,FN,roles
from .commercial_source_governance import CONTRACT,ROLES,sign_approval,evaluate_governed_mass
from .commercial_verifier_snapshot import snapshot
from .commercial_verify_worker import digest
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

ENROLL="aranya_probe_source_enrollment"
CALIBRATE="aranya_probe_calibration_review"
APPROVAL="public.aranya_probe_source_policy_approval"
ACTIVATOR="aranya_probe_source_activation_writer"
ATTEST="public.aranya_probe_source_activation_attestation"
CONTEXT="public.aranya_probe_source_activation_context"
RECEIPT="public.aranya_probe_record_governed_source"
RECEIPT_WRITER="aranya_probe_governed_receipt_writer"
ACTIVATE="public.aranya_probe_activate_source_policy"
REVOKE="public.aranya_probe_revoke_source_policy"
AUTH_ADMIN="aranya_probe_approval_revocation"
AUTH_REVOKE="public.aranya_probe_revoke_approval_authority"
LOCK="public.aranya_probe_lock_governed_source"
LOGIN_BY_ROLE=dict(zip(ROLES,(ENROLL,CALIBRATE)))
CONTEXT_OWNER="aranya_probe_governance_context_definer"
ACTIVATION_OWNER="aranya_probe_governance_activate_definer"
RECEIPT_OWNER="aranya_probe_governance_receipt_definer"
REVOCATION_OWNER="aranya_probe_governance_revoke_definer"
AUTH_REVOCATION_OWNER="aranya_probe_governance_approval_definer"
EXECUTION_ROLES={
    CONTEXT_OWNER:(LOCK+"(text)",CONTEXT+"(text,text)"),
    ACTIVATION_OWNER:(ACTIVATE+"(text,text)",),
    RECEIPT_OWNER:(RECEIPT+"(text,text)",),
    REVOCATION_OWNER:(REVOKE+"(text)",),
    AUTH_REVOCATION_OWNER:(AUTH_REVOKE+"(text,text)",),
}

def authorities_for(policy):
    authorities=[];approvals=[]
    for i,role in enumerate(ROLES):
        key=Ed25519PrivateKey.generate()
        a={"role":role,"authority_id":f"fixture-authority-{i}","organization_id":f"fixture-approval-org-{i}",
            "key_id":f"fixture-approval-key-{i}","public_key_hex":key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
            "scope_org_id":policy["organization_id"],"valid_from":100,"valid_until":250,"revoked":False}
        body={"contract":CONTRACT,"synthetic":True,"role":role,"authority_id":a["authority_id"],
            "key_id":a["key_id"],"policy_digest":digest(policy),"issued_at":120,"expires_at":200}
        authorities.append(a);approvals.append(sign_approval(body,key))
    return authorities,approvals

def install(owner,passwords,authorities):
    roles(owner,passwords)
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f"REVOKE UPDATE (proof,assessment_digest,recorded_at) ON {EVENT} FROM {RELY}")
        c.exec_driver_sql(f"REVOKE UPDATE (revoked) ON {POLICY} FROM {ADMIN}")
        c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION {FN}(text) FROM {RELY}")
        c.exec_driver_sql(f"""ALTER TABLE {POLICY}
          ADD COLUMN lifecycle_state text NOT NULL DEFAULT 'PENDING',
          ADD COLUMN authorities jsonb,
          ADD COLUMN authority_digest text,
          ADD COLUMN activation_digest text,
          ADD COLUMN activated_at timestamptz,
          ADD COLUMN revoked_at timestamptz,
          ADD COLUMN authority_revocations jsonb NOT NULL DEFAULT '{{}}'::jsonb""")
        c.execute(text(f"""UPDATE {POLICY} SET revoked=true,authorities=CAST(:a AS jsonb),authority_digest=:d"""),
            {"a":json.dumps(authorities),"d":digest(authorities)})
        c.exec_driver_sql(f"""ALTER TABLE {POLICY} ADD CHECK (
          authorities IS NOT NULL AND length(authority_digest)=64 AND (
          (lifecycle_state='PENDING' AND revoked AND activation_digest IS NULL AND activated_at IS NULL AND revoked_at IS NULL)
          OR (lifecycle_state='ACTIVE' AND NOT revoked AND length(activation_digest)=64 AND activated_at IS NOT NULL AND revoked_at IS NULL)
          OR (lifecycle_state='REVOKED' AND revoked AND revoked_at IS NOT NULL
              AND ((activation_digest IS NULL AND activated_at IS NULL) OR
              (length(activation_digest)=64 AND activated_at IS NOT NULL)))))""")
        c.exec_driver_sql(f"""CREATE TABLE {APPROVAL} (
          key_id text REFERENCES {POLICY}(key_id),
          role text NOT NULL CHECK(role IN ('SOURCE_ENROLLMENT','CALIBRATION_REVIEW')),
          policy_digest text NOT NULL CHECK(length(policy_digest)=64),
          envelope jsonb NOT NULL, PRIMARY KEY(key_id,role),
          CHECK(envelope->'body'->>'role'=role AND envelope->'body'->>'policy_digest'=policy_digest))""")
        c.exec_driver_sql(f"REVOKE ALL ON {APPROVAL} FROM PUBLIC")
        c.exec_driver_sql(f"ALTER TABLE {APPROVAL} ENABLE ROW LEVEL SECURITY")
        c.exec_driver_sql(f"GRANT SELECT ON {APPROVAL} TO {RELY}")
        c.exec_driver_sql(f"CREATE POLICY source_approval_read ON {APPROVAL} FOR SELECT TO {RELY} USING (key_id='fixture-source')")
        for role,login in LOGIN_BY_ROLE.items():
            c.exec_driver_sql(f"GRANT INSERT ON {APPROVAL} TO {login}")
            c.exec_driver_sql(f"""CREATE POLICY source_approval_{login} ON {APPROVAL} FOR INSERT TO {login}
                WITH CHECK(key_id='fixture-source' AND role='{role}')""")
        c.exec_driver_sql(f"""CREATE TABLE {ATTEST} (
          event_id text REFERENCES {EVENT}(event_id),
          phase text NOT NULL CHECK(phase IN ('ACTIVATION','RECEIPT')),
          context_digest text NOT NULL CHECK(length(context_digest)=64),
          assessment_digest text NOT NULL CHECK(length(assessment_digest)=64),
          proof jsonb, PRIMARY KEY(event_id,phase),
          CHECK((phase='ACTIVATION' AND proof IS NULL) OR (phase='RECEIPT' AND proof IS NOT NULL)))""")
        c.exec_driver_sql(f"REVOKE ALL ON {ATTEST} FROM PUBLIC")
        c.exec_driver_sql(f"GRANT INSERT ON {ATTEST} TO {RELY}")
        # Common lock order: exact event, policy, then business context.
        # Owner-side definer is fixture-only; no caller receives direct writes.
        c.exec_driver_sql(f"""CREATE FUNCTION {LOCK}(p_event text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record; p record;
          BEGIN
            IF session_user NOT IN ('{RELY}','{ACTIVATOR}','{RECEIPT_WRITER}') THEN RAISE EXCEPTION 'Governance authority required' USING ERRCODE='42501'; END IF;
            SELECT * INTO e FROM {EVENT} WHERE event_id=p_event FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Event unavailable' USING ERRCODE='42501'; END IF;
            IF e.recorded_at IS NOT NULL THEN RAISE EXCEPTION 'Event consumed' USING ERRCODE='23514'; END IF;
            SELECT * INTO p FROM {POLICY} WHERE key_id=e.key_id FOR UPDATE;
            IF NOT FOUND OR p.lifecycle_state='REVOKED' OR p.policy_digest IS DISTINCT FROM e.policy_digest
                OR p.authority_revocations <> '{{}}'::jsonb THEN
              RAISE EXCEPTION 'Policy unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.work_tasks t JOIN public.handovers h ON h.task_id=t.id
              WHERE h.id=e.handover_id FOR UPDATE OF t,h;
            IF NOT FOUND THEN RAISE EXCEPTION 'Context unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.journeys j JOIN public.work_tasks t ON t.journey_id=j.id
              JOIN public.handovers h ON h.task_id=t.id WHERE h.id=e.handover_id FOR SHARE OF j;
            IF NOT FOUND THEN RAISE EXCEPTION 'Journey unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.evidence_objects WHERE id=e.evidence_id FOR SHARE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Evidence unavailable' USING ERRCODE='42501'; END IF;
            RETURN p.lifecycle_state;
          END $$""")
        # Reuse the exact scoped context projection from attested receipt
        # qualification; include the pending policy and both approval envelopes.
        c.exec_driver_sql(f"""CREATE FUNCTION {CONTEXT}(p_event text,p_state text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record; p record; ctx jsonb; approvals jsonb;
          BEGIN
            IF p_state NOT IN ('PENDING','ACTIVE') OR {LOCK}(p_event) IS DISTINCT FROM p_state THEN
              RAISE EXCEPTION 'Policy not in required state' USING ERRCODE='23514'; END IF;
            SELECT * INTO e FROM {EVENT} WHERE event_id=p_event;
            SELECT * INTO p FROM {POLICY} WHERE key_id=e.key_id;
            SELECT jsonb_agg(to_jsonb(a) ORDER BY role) INTO approvals FROM {APPROVAL} a
              WHERE key_id=e.key_id AND policy_digest=e.policy_digest;
            IF approvals IS NULL OR jsonb_array_length(approvals)<>2 THEN
              RAISE EXCEPTION 'Two exact approvals required' USING ERRCODE='23514'; END IF;
            SELECT jsonb_build_array(to_jsonb(e),to_jsonb(p),approvals,
              jsonb_build_array(t.id,t.journey_id,t.evidence_required,t.state),
              jsonb_build_array(h.id,h.task_id,h.from_party,h.to_party,h.quantity,h.unit,h.notes,h.evidence_id,h.state,h.accepted_by),
              jsonb_build_array(j.id,j.stakeholder_id),
              jsonb_build_array(s.handover_id,s.task_id,s.organization_id,s.journey_id,s.sender_id,s.recipient_id),
              jsonb_build_array(js.journey_id,js.owner_id,js.organization_id),
              jsonb_build_array(hp.handover_id,hp.packet,hp.packet_digest),
              jsonb_build_array(a.handover_id,a.recipient_id,a.packet_digest,a.note),
              jsonb_build_array(v.evidence_id,v.task_id,v.owner_id,v.organization_id,v.evidence_type,v.content_hash,v.payload),
              jsonb_build_array(r.id,r.entity_id,r.captured_by,r.evidence_type,r.content_hash,r.size_bytes,r.storage_status))
              INTO ctx FROM public.handovers h JOIN public.work_tasks t ON t.id=h.task_id
              JOIN public.journeys j ON j.id=t.journey_id
              JOIN public.commercial_handover_scope s ON s.handover_id=h.id
              JOIN public.commercial_journey_scope js ON js.journey_id=j.id
              JOIN public.commercial_handover_packets hp ON hp.handover_id=h.id
              JOIN public.commercial_handover_acknowledgements a ON a.handover_id=h.id
              JOIN public.commercial_task_evidence v ON v.task_id=t.id AND v.evidence_id=e.evidence_id
              JOIN public.evidence_objects r ON r.id=v.evidence_id
              WHERE h.id=e.handover_id AND v.content_hash=e.measurement_hash
                AND r.content_hash=v.content_hash AND encode(sha256(v.payload),'hex')=v.content_hash
                AND t.state='EVIDENCE_PENDING' AND h.state='ACCEPTED';
            IF NOT FOUND THEN RAISE EXCEPTION 'Source context changed' USING ERRCODE='23514'; END IF;
            RETURN encode(sha256(convert_to(ctx::text,'UTF8')),'hex');
          END $$""")
        c.exec_driver_sql(f"""CREATE FUNCTION {ACTIVATE}(p_event text,p_digest text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record; a record; ctx text;
          BEGIN
            IF session_user<>'{ACTIVATOR}' THEN RAISE EXCEPTION 'Activation writer required' USING ERRCODE='42501'; END IF;
            ctx:={CONTEXT}(p_event,'PENDING');
            SELECT key_id INTO e FROM {EVENT} WHERE event_id=p_event;
            SELECT * INTO a FROM {ATTEST} WHERE event_id=p_event AND phase='ACTIVATION';
            IF NOT FOUND OR a.context_digest IS DISTINCT FROM ctx OR a.assessment_digest IS DISTINCT FROM p_digest
            THEN RAISE EXCEPTION 'Exact current activation attestation required' USING ERRCODE='23514'; END IF;
            UPDATE {POLICY} SET lifecycle_state='ACTIVE',revoked=false,
              activation_digest=p_digest,activated_at=clock_timestamp()
              WHERE key_id=e.key_id AND lifecycle_state='PENDING';
            IF NOT FOUND THEN RAISE EXCEPTION 'Policy not pending' USING ERRCODE='23514'; END IF;
            RETURN 'ACTIVE';
          END $$""")
        c.exec_driver_sql(f"""CREATE FUNCTION {RECEIPT}(p_event text,p_digest text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE a record; ctx text;
          BEGIN
            IF session_user<>'{RECEIPT_WRITER}' THEN RAISE EXCEPTION 'Receipt writer required' USING ERRCODE='42501'; END IF;
            ctx:={CONTEXT}(p_event,'ACTIVE');
            SELECT * INTO a FROM {ATTEST} WHERE event_id=p_event AND phase='RECEIPT';
            IF NOT FOUND OR a.context_digest IS DISTINCT FROM ctx OR a.assessment_digest IS DISTINCT FROM p_digest
            THEN RAISE EXCEPTION 'Exact current governed receipt attestation required' USING ERRCODE='23514'; END IF;
            UPDATE {EVENT} SET proof=a.proof,assessment_digest=a.assessment_digest,recorded_at=clock_timestamp()
              WHERE event_id=p_event AND recorded_at IS NULL;
            IF NOT FOUND THEN RAISE EXCEPTION 'Event consumed' USING ERRCODE='23514'; END IF;
            RETURN a.assessment_digest;
          END $$""")
        c.exec_driver_sql(f"""CREATE FUNCTION {REVOKE}(p_key text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          BEGIN
            IF session_user<>'{ADMIN}' THEN RAISE EXCEPTION 'Revocation authority required' USING ERRCODE='42501'; END IF;
            UPDATE {POLICY} SET lifecycle_state='REVOKED',revoked=true,revoked_at=clock_timestamp()
              WHERE key_id=p_key AND lifecycle_state IN ('PENDING','ACTIVE');
            IF NOT FOUND THEN RAISE EXCEPTION 'Policy unavailable' USING ERRCODE='23514'; END IF;
            RETURN 'REVOKED';
          END $$""")
        # Revocation and receipt serialize on the same policy row. Preserve
        # original authority pins rather than replacing trust after approval.
        c.exec_driver_sql(f"""CREATE FUNCTION {AUTH_REVOKE}(p_key text,p_authority_key text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          BEGIN
            IF session_user<>'{AUTH_ADMIN}' THEN RAISE EXCEPTION 'Approval revocation authority required' USING ERRCODE='42501'; END IF;
            UPDATE {POLICY} p SET authority_revocations=p.authority_revocations ||
              jsonb_build_object(p_authority_key,clock_timestamp())
              WHERE p.key_id=p_key AND NOT (p.authority_revocations ? p_authority_key)
              AND EXISTS (SELECT 1 FROM jsonb_array_elements(p.authorities) a WHERE a->>'key_id'=p_authority_key);
            IF NOT FOUND THEN RAISE EXCEPTION 'Approval credential unavailable' USING ERRCODE='23514'; END IF;
            RETURN 'REVOKED';
          END $$""")
        for fn,signature,login in ((AUTH_REVOKE,"text,text",AUTH_ADMIN),(LOCK,"text",RELY),(CONTEXT,"text,text",RELY),(ACTIVATE,"text,text",ACTIVATOR),(RECEIPT,"text,text",RECEIPT_WRITER),(REVOKE,"text",ADMIN)):
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({signature}) FROM PUBLIC")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({signature}) TO {login}")
        install_execution_roles(c)

def install_execution_roles(c):
    for role in EXECUTION_ROLES:
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Governance execution role exists")
        c.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
    for table in (EVENT,POLICY):
        c.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN lab_lock_pad boolean NOT NULL DEFAULT false CHECK(NOT lab_lock_pad)")
    for grant in (
        f"SELECT, UPDATE (lab_lock_pad) ON {EVENT}",
        f"SELECT, UPDATE (lab_lock_pad) ON {POLICY}",
        f"SELECT ON {APPROVAL}",
        "SELECT (id,journey_id,evidence_required,state), UPDATE (updated_at) ON public.work_tasks",
        "SELECT (id,task_id,from_party,to_party,quantity,unit,notes,evidence_id,state,accepted_by), UPDATE (created_at) ON public.handovers",
        "SELECT (id,stakeholder_id), UPDATE (updated_at) ON public.journeys",
        "SELECT (handover_id,task_id,organization_id,journey_id,sender_id,recipient_id) ON public.commercial_handover_scope",
        "SELECT (journey_id,owner_id,organization_id) ON public.commercial_journey_scope",
        "SELECT (handover_id,packet,packet_digest) ON public.commercial_handover_packets",
        "SELECT (handover_id,recipient_id,packet_digest,note) ON public.commercial_handover_acknowledgements",
        "SELECT (evidence_id,task_id,owner_id,organization_id,evidence_type,content_hash,payload) ON public.commercial_task_evidence",
        "SELECT (id,entity_id,captured_by,evidence_type,content_hash,size_bytes,storage_status), UPDATE (mime_type) ON public.evidence_objects",
    ):
        c.exec_driver_sql(f"GRANT {grant} TO {CONTEXT_OWNER}")
    c.exec_driver_sql(f"CREATE POLICY source_approval_context ON {APPROVAL} FOR SELECT TO {CONTEXT_OWNER} USING (key_id='fixture-source')")
    for role in (ACTIVATION_OWNER,RECEIPT_OWNER):
        c.exec_driver_sql(f"GRANT SELECT ON {ATTEST} TO {role}")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {CONTEXT}(text,text) TO {role}")
    # Activation reads the event's key only; replace SELECT * in its routine
    # with the exact event key projection before ownership transfer.
    c.exec_driver_sql(f"GRANT SELECT (event_id,key_id) ON {EVENT} TO {ACTIVATION_OWNER}")
    c.exec_driver_sql(f"GRANT SELECT (key_id,lifecycle_state), UPDATE (lifecycle_state,revoked,activation_digest,activated_at) ON {POLICY} TO {ACTIVATION_OWNER}")
    c.exec_driver_sql(f"GRANT SELECT (event_id,recorded_at), UPDATE (proof,assessment_digest,recorded_at) ON {EVENT} TO {RECEIPT_OWNER}")
    c.exec_driver_sql(f"GRANT SELECT (key_id,lifecycle_state), UPDATE (lifecycle_state,revoked,revoked_at) ON {POLICY} TO {REVOCATION_OWNER}")
    c.exec_driver_sql(f"GRANT SELECT (key_id,authorities,authority_revocations), UPDATE (authority_revocations) ON {POLICY} TO {AUTH_REVOCATION_OWNER}")
    for role,routines in EXECUTION_ROLES.items():
        c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {role}")
        for fn in routines:
            c.exec_driver_sql(f"ALTER FUNCTION {fn} OWNER TO {role}")
        c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {role}")

def inspect_execution_roles(owner):
    checks=0
    with owner.begin() as c:
        identity(c)
        for role,routines in EXECUTION_ROLES.items():
            def check(ok):
                nonlocal checks
                require(ok,"Governance execution role assurance failed")
                checks+=1
            check(scalar(c,"SELECT NOT (rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication OR rolinherit) FROM pg_roles WHERE rolname=:r",{"r":role}))
            check(scalar(c,"SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=:r) OR roleid=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":role})==0)
            check(scalar(c,"SELECT count(*) FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":role})==0)
            check(not scalar(c,"SELECT has_schema_privilege(:r,'public','CREATE') OR has_database_privilege(:r,current_database(),'CREATE')",{"r":role}))
            check(scalar(c,"SELECT count(*) FROM pg_proc WHERE proowner=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":role})==len(routines))
            for fn in routines:
                check(scalar(c,"SELECT p.prosecdef AND p.proowner=(SELECT oid FROM pg_roles WHERE rolname=:r) AND p.proconfig=ARRAY['search_path=pg_catalog'] FROM pg_proc p WHERE p.oid=to_regprocedure(:f)",{"r":role,"f":fn}))
                check(not scalar(c,"SELECT EXISTS (SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure(:f) AND a.grantee=0 AND a.privilege_type='EXECUTE')",{"f":fn}))
            c.exec_driver_sql(f"SET LOCAL ROLE {role}")
            try:
                statements=[
                    f"INSERT INTO {APPROVAL} SELECT * FROM {APPROVAL} WHERE false",
                    f"UPDATE {APPROVAL} SET envelope=envelope WHERE false",
                    f"DELETE FROM {ATTEST} WHERE false",
                    f"UPDATE {ATTEST} SET assessment_digest='forged' WHERE false",
                    f"UPDATE {POLICY} SET authority_digest='forged' WHERE false",
                    f"UPDATE {EVENT} SET measurement_hash='forged' WHERE false",
                    "UPDATE public.work_tasks SET state='COMPLETED' WHERE false",
                    "UPDATE public.handovers SET quantity=3 WHERE false",
                    "UPDATE public.evidence_objects SET content_hash='forged' WHERE false",
                    "SELECT * FROM public.forest_units","SELECT * FROM public.settlements",
                    "CREATE TABLE public.governance_definer_forbidden(id integer)",
                ]
                if role!=RECEIPT_OWNER:
                    statements.append(f"UPDATE {EVENT} SET proof=NULL WHERE false")
                if role!=AUTH_REVOCATION_OWNER:
                    statements.append(f"UPDATE {POLICY} SET authority_revocations=authority_revocations WHERE false")
                if role not in (ACTIVATION_OWNER,REVOCATION_OWNER):
                    statements.append(f"UPDATE {POLICY} SET revoked=true WHERE false")
                if role!=ACTIVATION_OWNER:
                    statements.append(f"UPDATE {POLICY} SET activation_digest='forged' WHERE false")
                if role!=REVOCATION_OWNER:
                    statements.append(f"UPDATE {POLICY} SET revoked_at=clock_timestamp() WHERE false")
                if role!=CONTEXT_OWNER:
                    statements.append("SELECT * FROM public.commercial_task_evidence")
                for stmt in statements:
                    expect_sqlstate(c,stmt,"42501");checks+=1
            finally:
                c.exec_driver_sql("RESET ROLE")
    return checks

def submit(c,approval):
    role=approval["body"]["role"]
    c.execute(text(f"""INSERT INTO {APPROVAL}(key_id,role,policy_digest,envelope)
        VALUES ('fixture-source',:role,:d,CAST(:envelope AS jsonb))"""),
        {"role":role,"d":approval["body"]["policy_digest"],"envelope":json.dumps(approval)})

def verify_current(c,event,proof,*,activate=False,receipt=False,now=175):
    require(not (activate and receipt),"Distinct attestation phases required")
    check_runtime_role(c)
    require(scalar(c,"SELECT session_user")==RELY,"Wrong governance verifier")
    state=scalar(c,f"SELECT {LOCK}(:e)",{"e":event})
    if state!=("PENDING" if activate else "ACTIVE"):
        raise ValueError("Policy not available for requested action")
    e=c.execute(text(f"SELECT * FROM {EVENT} WHERE event_id=:e"),{"e":event}).mappings().one()
    p=c.execute(text(f"SELECT * FROM {POLICY} WHERE key_id=:k"),{"k":e["key_id"]}).mappings().one()
    approvals=c.execute(text(f"SELECT envelope FROM {APPROVAL} WHERE key_id=:k ORDER BY role"),{"k":e["key_id"]}).scalars().all()
    packet=snapshot(c,"handover",e["handover_id"],read_schema=SCHEMA)
    result=evaluate_governed_mass(packet,e["criterion"],proof,p["policy"],list(approvals),p["authorities"],
        expected_criteria_digest=e["criterion_digest"],expected_policy_digest=e["policy_digest"],
        expected_authority_digest=p["authority_digest"],expected_event_id=event,now=now)
    if result["state"]!="SYNTHETIC_SIGNED_CRITERIA_MATCH":
        raise ValueError("Governed measurement not qualified")
    if activate or receipt:
        ctx=scalar(c,f"SELECT {CONTEXT}(:e,:s)",{"e":event,"s":"PENDING" if activate else "ACTIVE"})
        c.execute(text(f"""INSERT INTO {ATTEST}(event_id,phase,context_digest,assessment_digest,proof)
            VALUES (:e,:phase,:c,:d,CAST(:proof AS jsonb))"""),
            {"e":event,"phase":"ACTIVATION" if activate else "RECEIPT","c":ctx,"d":digest(result),
             "proof":None if activate else json.dumps(proof)})
    return result

def state(owner):
    with owner.connect() as c:
        identity(c)
        return c.execute(text(f"SELECT lifecycle_state,revoked,activation_digest,activated_at,revoked_at FROM {POLICY}")).one()

def reject_verify(engine,event,proof,**kw):
    try:
        with engine.begin() as c:
            verify_current(c,event,proof,**kw)
    except ValueError:
        return
    raise RuntimeError("Unapproved policy accepted")

def run(owner,*,revoke_before_receipt=False,revoke_approver=False):
    require(not (revoke_before_receipt and revoke_approver),"Separate revocation scenarios required")
    field,policy,event,proof,mh=prepare_fixture(owner)
    authorities,approvals=authorities_for(policy)
    setup(owner,field,policy,event)
    passwords={r:token_hex(32) for r in (RELY,ADMIN,ENROLL,CALIBRATE,ACTIVATOR,RECEIPT_WRITER,AUTH_ADMIN)}
    engines={}
    installed=False
    checks=0
    try:
        install(owner,passwords,authorities);installed=True
        definer_checks=inspect_execution_roles(owner)
        for role,pw in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=pw),poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(scalar(c,"SELECT session_user")==role,"Wrong governance login");checks+=1
                for stmt in (f"UPDATE {POLICY} SET revoked=false WHERE false",
                    f"UPDATE {POLICY} SET lifecycle_state='ACTIVE' WHERE false",
                    f"UPDATE {POLICY} SET authority_revocations='{{}}'::jsonb WHERE false",
                    f"UPDATE {EVENT} SET proof=NULL WHERE false",
                    f"UPDATE {APPROVAL} SET envelope=envelope WHERE false",
                    f"DELETE FROM {APPROVAL} WHERE false",f"UPDATE {ATTEST} SET assessment_digest='forged' WHERE false",
                    f"DELETE FROM {ATTEST} WHERE false","SET ROLE aranya_lab",
                    *("SET ROLE "+execution_role for execution_role in EXECUTION_ROLES)):
                    expect_sqlstate(c,stmt,"42501");checks+=1
                if role!=ACTIVATOR:
                    expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{'0'*64}')","42501");checks+=1
                if role!=RELY:
                    expect_sqlstate(c,f"INSERT INTO {ATTEST} SELECT * FROM {ATTEST} WHERE false","42501");checks+=1
                if role!=RECEIPT_WRITER:
                    expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{'0'*64}')","42501");checks+=1
                if role in (ACTIVATOR,RECEIPT_WRITER):
                    for stmt in (f"SELECT * FROM {ATTEST}",f"SELECT * FROM {EVENT}",f"SELECT * FROM {POLICY}",
                        f"SELECT * FROM {APPROVAL}",f"SELECT * FROM {SCHEMA}.handovers","SET ROLE "+RELY):
                        expect_sqlstate(c,stmt,"42501");checks+=1
                if role!=AUTH_ADMIN:
                    expect_sqlstate(c,f"SELECT {AUTH_REVOKE}('fixture-source','fixture-approval-key-0')","42501");checks+=1
                else:
                    for stmt in (f"SELECT * FROM {POLICY}",f"SELECT * FROM {APPROVAL}",f"SELECT * FROM {EVENT}",
                        f"SELECT * FROM {ATTEST}","SET ROLE "+RELY):
                        expect_sqlstate(c,stmt,"42501");checks+=1
                if role!=ADMIN:
                    expect_sqlstate(c,f"SELECT {REVOKE}('fixture-source')","42501");checks+=1
        rely,admin,enroll,calibrate,writer,receipt_writer,auth_admin=(engines[r] for r in (RELY,ADMIN,ENROLL,CALIBRATE,ACTIVATOR,RECEIPT_WRITER,AUTH_ADMIN))
        require(tuple(state(owner))==("PENDING",True,None,None,None),"Policy not initially inactive");checks+=1
        reject_verify(rely,event,proof);checks+=1
        with receipt_writer.begin() as c:
            expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{'0'*64}')","23514");checks+=1
        reject_verify(rely,event,proof,activate=True);checks+=1
        with writer.begin() as c:
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{'0'*64}')","23514");checks+=1
        # A distinct approver cannot submit another role, even a valid envelope.
        from sqlalchemy.exc import DBAPIError
        def deny_submit(engine,envelope,code):
            try:
                with engine.begin() as c:submit(c,envelope)
            except DBAPIError as exc:
                require(getattr(exc.orig,"sqlstate",None)==code,"Unexpected approval rejection")
            else:raise RuntimeError("Forbidden approval recorded")
        deny_submit(enroll,approvals[1],"42501");checks+=1
        deny_submit(calibrate,approvals[0],"42501");checks+=1
        deny_submit(rely,approvals[0],"42501");checks+=1
        with enroll.begin() as c:submit(c,approvals[0])
        reject_verify(rely,event,proof,activate=True);checks+=1
        deny_submit(enroll,approvals[0],"23505");checks+=1
        # Cryptographic verification must reject a correctly scoped but forged approval.
        with calibrate.begin() as c:submit(c,{**approvals[1],"signature_hex":"0"*128})
        reject_verify(rely,event,proof,activate=True);checks+=1
        with writer.begin() as c:
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{'0'*64}')","23514");checks+=1
        # Owner correction is only fixture setup, never an ordinary approver permission.
        with owner.begin() as c:
            identity(c)
            c.execute(text(f"DELETE FROM {APPROVAL} WHERE role='CALIBRATION_REVIEW'"))
        with calibrate.begin() as c:submit(c,approvals[1])
        with rely.connect() as c:
            tx=c.begin()
            try:tentative=verify_current(c,event,proof,activate=True)
            finally:tx.rollback()
        require(state(owner).lifecycle_state=="PENDING","Attestation rollback failed");checks+=1
        with owner.connect() as c:
            identity(c)
            require(scalar(c,f"SELECT count(*) FROM {ATTEST}")==0,"Rolled-back attestation persisted");checks+=1
        with rely.begin() as c:result=verify_current(c,event,proof,activate=True)
        require(result==tentative and state(owner).lifecycle_state=="PENDING","Attestation activated policy");checks+=1
        with writer.begin() as c:
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{'0'*64}')","23514");checks+=1
        eid=field["criterion"]["measurement_id"]
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),{"h":"0"*64,"e":eid})
        try:
            with writer.begin() as c:
                expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{digest(result)}')","23514");checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),{"h":mh,"e":eid})
        with writer.connect() as c:
            tx=c.begin()
            try:
                require(scalar(c,f"SELECT {ACTIVATE}(:e,:d)",{"e":event,"d":digest(result)})=="ACTIVE","Activation failed")
            finally:tx.rollback()
        require(state(owner).lifecycle_state=="PENDING","Activation rollback failed");checks+=1
        with writer.begin() as c:
            require(scalar(c,f"SELECT {ACTIVATE}(:e,:d)",{"e":event,"d":digest(result)})=="ACTIVE","Activation failed")
        require(state(owner).activation_digest==digest(result),"Activation binding mismatch");checks+=1
        with writer.begin() as c:
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{digest(result)}')","23514");checks+=1
        with rely.begin() as c:
            require(verify_current(c,event,proof)==result,"Active policy assessment mismatch");checks+=1
        reject_verify(rely,event,proof,activate=True);checks+=1
        reject_verify(rely,event,proof,now=200);checks+=1
        with receipt_writer.begin() as c:
            expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{digest(result)}')","23514");checks+=1
        with rely.begin() as c:
            require(verify_current(c,event,proof,receipt=True)==result,"Governed receipt assessment mismatch");checks+=1
        with receipt_writer.begin() as c:
            expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{'0'*64}')","23514");checks+=1
        if revoke_approver:
            with auth_admin.begin() as c:
                expect_sqlstate(c,f"SELECT {AUTH_REVOKE}('fixture-source','unknown')","23514");checks+=1
            with auth_admin.connect() as c:
                tx=c.begin()
                try:
                    require(scalar(c,f"SELECT {AUTH_REVOKE}('fixture-source','fixture-approval-key-0')")=="REVOKED","Approval revocation failed")
                finally:tx.rollback()
            with rely.begin() as c:
                require(verify_current(c,event,proof)==result,"Rolled-back revocation blocked active policy");checks+=1
            with auth_admin.begin() as c:
                require(scalar(c,f"SELECT {AUTH_REVOKE}('fixture-source','fixture-approval-key-0')")=="REVOKED","Approval revocation failed");checks+=1
                expect_sqlstate(c,f"SELECT {AUTH_REVOKE}('fixture-source','fixture-approval-key-0')","23514");checks+=1
            with rely.begin() as c:
                expect_sqlstate(c,f"SELECT {LOCK}('{event}')","42501");checks+=1
            with receipt_writer.begin() as c:
                expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{digest(result)}')","42501");checks+=1
            with owner.connect() as c:
                identity(c)
                require(scalar(c,f"SELECT lifecycle_state='ACTIVE' AND NOT revoked AND authority_revocations ? 'fixture-approval-key-0' FROM {POLICY}"),"Approval revocation changed source history");checks+=1
        if not (revoke_before_receipt or revoke_approver):
            with receipt_writer.connect() as c:
                tx=c.begin()
                try:
                    require(scalar(c,f"SELECT {RECEIPT}(:e,:d)",{"e":event,"d":digest(result)})==digest(result),"Receipt failed")
                finally:tx.rollback()
            with owner.connect() as c:
                identity(c)
                require(scalar(c,f"SELECT count(*) FROM {EVENT} WHERE recorded_at IS NOT NULL")==0,"Receipt rollback leaked");checks+=1
            barrier=Barrier(2,timeout=5)
            def record():
                try:
                    with receipt_writer.begin() as c:
                        c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                        barrier.wait()
                        require(scalar(c,f"SELECT {RECEIPT}(:e,:d)",{"e":event,"d":digest(result)})==digest(result),"Receipt mismatch")
                    return "committed"
                except DBAPIError as exc:
                    return getattr(exc.orig,"sqlstate",None)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(record) for _ in range(2)]
                outcomes=sorted(f.result(timeout=25) for f in futures)
            require(outcomes==["23514","committed"],"Governed receipt replay succeeded");checks+=2
        with admin.begin() as c:
            require(scalar(c,f"SELECT {REVOKE}('fixture-source')")=="REVOKED","Revocation failed");checks+=1
        denied_code="42501" if (revoke_before_receipt or revoke_approver) else "23514"
        with rely.begin() as c:
            expect_sqlstate(c,f"SELECT {LOCK}('{event}')",denied_code);checks+=1
        with writer.begin() as c:
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{digest(result)}')",denied_code);checks+=1
        with receipt_writer.begin() as c:
            expect_sqlstate(c,f"SELECT {RECEIPT}('{event}','{digest(result)}')",denied_code);checks+=1
        require(state(owner).revoked and state(owner).revoked_at is not None and
            state(owner).activation_digest==digest(result),"Revocation lost history");checks+=1
        with owner.connect() as c:
            identity(c)
            e=c.execute(text(f"SELECT proof,assessment_digest,recorded_at FROM {EVENT}")).one()
            if revoke_before_receipt or revoke_approver:
                require(tuple(e)==(None,None,None),"Revoked policy receipt recorded")
            else:
                require(e.proof==proof and e.assessment_digest==digest(result) and e.recorded_at is not None,"Governed receipt binding lost")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":field["criterion"]["task_id"]})==0,"Unexpected settlement");checks+=2
        return {"governed_source_lifecycle_checks":checks,"direct_login_roles":7,"dedicated_nologin_definers":len(EXECUTION_ROLES),
            "definer_catalog_and_denial_checks":definer_checks,"governed_receipt_committed":not (revoke_before_receipt or revoke_approver),
            "approver_revocation_before_receipt_denied":revoke_approver,
            "revocation_before_receipt_denied":revoke_before_receipt,
            "two_exact_signed_approvals_verified":True,"activation_rollback":True,
            "revocation_terminal":True,"trusted_activation_attester":True,"writer_requires_exact_attestation":True,
            "independent_administration":False,"production_authorized":False}
    finally:
        for engine in engines.values():engine.dispose()
        with owner.begin() as c:
            identity(c)
            if installed:
                for fn,sig in ((AUTH_REVOKE,"text,text"),(RECEIPT,"text,text"),(ACTIVATE,"text,text"),(REVOKE,"text"),(CONTEXT,"text,text"),(LOCK,"text")):
                    c.exec_driver_sql(f"DROP FUNCTION {fn}({sig})")
                c.exec_driver_sql(f"DROP TABLE {ATTEST}")
                c.exec_driver_sql(f"DROP TABLE {APPROVAL}")
            c.exec_driver_sql(f"DROP FUNCTION IF EXISTS {FN}(text)")
            c.exec_driver_sql(f"DROP TRIGGER IF EXISTS source_event_freeze ON {EVENT}")
            c.exec_driver_sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            c.exec_driver_sql(f"DROP TABLE {EVENT}")
            c.exec_driver_sql(f"DROP TABLE {POLICY}")
            for role in (*passwords,*EXECUTION_ROLES):
                if scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role}):
                    c.exec_driver_sql(f"DROP OWNED BY {role}")
                    c.exec_driver_sql(f"DROP ROLE {role}")

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
        and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))
    print(json.dumps(run(engine,revoke_before_receipt=True),sort_keys=True))
    print(json.dumps(run(engine,revoke_approver=True),sort_keys=True))

if __name__=="__main__":
    main()
