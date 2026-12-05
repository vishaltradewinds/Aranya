"""Disposable native dual-authority policy lifecycle qualification.

Reuses the existing signed measured-handover, source policy, event and scoped
snapshot views. Approval identities are separate DB logins, but fixture keys
and trusted activation verifier are controlled by the lab. No production
enrollment, permanent authority registry or event-receipt mutation.
"""
import json
from secrets import token_hex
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
ACTIVATE="public.aranya_probe_activate_source_policy"
REVOKE="public.aranya_probe_revoke_source_policy"
LOCK="public.aranya_probe_lock_governed_source"
LOGIN_BY_ROLE=dict(zip(ROLES,(ENROLL,CALIBRATE)))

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
          ADD COLUMN revoked_at timestamptz""")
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
        # Common lock order: exact event, policy, then business context.
        # Owner-side definer is fixture-only; no caller receives direct writes.
        c.exec_driver_sql(f"""CREATE FUNCTION {LOCK}(p_event text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record; p record;
          BEGIN
            IF session_user<>'{RELY}' THEN RAISE EXCEPTION 'Verifier required' USING ERRCODE='42501'; END IF;
            SELECT * INTO e FROM {EVENT} WHERE event_id=p_event AND recorded_at IS NULL FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Event unavailable' USING ERRCODE='42501'; END IF;
            SELECT * INTO p FROM {POLICY} WHERE key_id=e.key_id FOR UPDATE;
            IF NOT FOUND OR p.lifecycle_state='REVOKED' OR p.policy_digest IS DISTINCT FROM e.policy_digest THEN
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
        c.exec_driver_sql(f"""CREATE FUNCTION {ACTIVATE}(p_event text,p_digest text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record;
          BEGIN
            IF session_user<>'{RELY}' THEN RAISE EXCEPTION 'Verifier required' USING ERRCODE='42501'; END IF;
            IF {LOCK}(p_event)<>'PENDING' THEN RAISE EXCEPTION 'Policy not pending' USING ERRCODE='23514'; END IF;
            SELECT * INTO e FROM {EVENT} WHERE event_id=p_event;
            IF p_digest IS NULL OR p_digest !~ '^[0-9a-f]{{64}}$' OR
              (SELECT count(*) FROM {APPROVAL} WHERE key_id=e.key_id AND policy_digest=e.policy_digest)<>2
            THEN RAISE EXCEPTION 'Two exact approvals required' USING ERRCODE='23514'; END IF;
            UPDATE {POLICY} SET lifecycle_state='ACTIVE',revoked=false,
              activation_digest=p_digest,activated_at=clock_timestamp()
              WHERE key_id=e.key_id AND lifecycle_state='PENDING';
            IF NOT FOUND THEN RAISE EXCEPTION 'Policy not pending' USING ERRCODE='23514'; END IF;
            RETURN 'ACTIVE';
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
        for fn,signature,login in ((LOCK,"text",RELY),(ACTIVATE,"text,text",RELY),(REVOKE,"text",ADMIN)):
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({signature}) FROM PUBLIC")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({signature}) TO {login}")

def submit(c,approval):
    role=approval["body"]["role"]
    c.execute(text(f"""INSERT INTO {APPROVAL}(key_id,role,policy_digest,envelope)
        VALUES ('fixture-source',:role,:d,CAST(:envelope AS jsonb))"""),
        {"role":role,"d":approval["body"]["policy_digest"],"envelope":json.dumps(approval)})

def verify_current(c,event,proof,*,activate=False,now=175):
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
    if activate:
        require(scalar(c,f"SELECT {ACTIVATE}(:e,:d)",{"e":event,"d":digest(result)})=="ACTIVE","Activation failed")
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

def run(owner):
    field,policy,event,proof,mh=prepare_fixture(owner)
    authorities,approvals=authorities_for(policy)
    setup(owner,field,policy,event)
    passwords={r:token_hex(32) for r in (RELY,ADMIN,ENROLL,CALIBRATE)}
    engines={}
    installed=False
    checks=0
    try:
        install(owner,passwords,authorities);installed=True
        for role,pw in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=pw),poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(scalar(c,"SELECT session_user")==role,"Wrong governance login");checks+=1
                for stmt in (f"UPDATE {POLICY} SET revoked=false WHERE false",
                    f"UPDATE {POLICY} SET lifecycle_state='ACTIVE' WHERE false",
                    f"UPDATE {EVENT} SET proof=NULL WHERE false",
                    f"UPDATE {APPROVAL} SET envelope=envelope WHERE false",
                    f"DELETE FROM {APPROVAL} WHERE false","SET ROLE aranya_lab"):
                    expect_sqlstate(c,stmt,"42501");checks+=1
                if role!=RELY:
                    expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{'0'*64}')","42501");checks+=1
                if role!=ADMIN:
                    expect_sqlstate(c,f"SELECT {REVOKE}('fixture-source')","42501");checks+=1
        rely,admin,enroll,calibrate=(engines[r] for r in (RELY,ADMIN,ENROLL,CALIBRATE))
        require(tuple(state(owner))==("PENDING",True,None,None,None),"Policy not initially inactive");checks+=1
        reject_verify(rely,event,proof);checks+=1
        reject_verify(rely,event,proof,activate=True);checks+=1
        with rely.begin() as c:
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
        # Owner correction is only fixture setup, never an ordinary approver permission.
        with owner.begin() as c:
            identity(c)
            c.execute(text(f"DELETE FROM {APPROVAL} WHERE role='CALIBRATION_REVIEW'"))
        with calibrate.begin() as c:submit(c,approvals[1])
        with rely.connect() as c:
            tx=c.begin()
            try:tentative=verify_current(c,event,proof,activate=True)
            finally:tx.rollback()
        require(state(owner).lifecycle_state=="PENDING","Activation rollback failed");checks+=1
        with rely.begin() as c:result=verify_current(c,event,proof,activate=True)
        require(result==tentative and state(owner).activation_digest==digest(result),"Activation binding mismatch");checks+=1
        with rely.begin() as c:
            require(verify_current(c,event,proof)==result,"Active policy assessment mismatch");checks+=1
        reject_verify(rely,event,proof,activate=True);checks+=1
        reject_verify(rely,event,proof,now=200);checks+=1
        with admin.begin() as c:
            require(scalar(c,f"SELECT {REVOKE}('fixture-source')")=="REVOKED","Revocation failed");checks+=1
        with rely.begin() as c:
            expect_sqlstate(c,f"SELECT {LOCK}('{event}')","42501");checks+=1
            expect_sqlstate(c,f"SELECT {ACTIVATE}('{event}','{digest(result)}')","42501");checks+=1
        require(state(owner).revoked and state(owner).revoked_at is not None and
            state(owner).activation_digest==digest(result),"Revocation lost history");checks+=1
        with owner.connect() as c:
            identity(c)
            require(scalar(c,f"SELECT count(*) FROM {EVENT} WHERE recorded_at IS NOT NULL")==0,"Unexpected event receipt")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":field["criterion"]["task_id"]})==0,"Unexpected settlement");checks+=2
        return {"governed_source_lifecycle_checks":checks,"direct_login_roles":4,
            "two_exact_signed_approvals_verified":True,"activation_rollback":True,
            "revocation_terminal":True,"trusted_activation_service":True,
            "independent_administration":False,"production_authorized":False}
    finally:
        for engine in engines.values():engine.dispose()
        with owner.begin() as c:
            identity(c)
            if installed:
                for fn,sig in ((ACTIVATE,"text,text"),(REVOKE,"text"),(LOCK,"text")):
                    c.exec_driver_sql(f"DROP FUNCTION {fn}({sig})")
                c.exec_driver_sql(f"DROP TABLE {APPROVAL}")
            c.exec_driver_sql(f"DROP FUNCTION IF EXISTS {FN}(text)")
            c.exec_driver_sql(f"DROP TRIGGER IF EXISTS source_event_freeze ON {EVENT}")
            c.exec_driver_sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            c.exec_driver_sql(f"DROP TABLE {EVENT}")
            c.exec_driver_sql(f"DROP TABLE {POLICY}")
            for role in passwords:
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

if __name__=="__main__":
    main()
