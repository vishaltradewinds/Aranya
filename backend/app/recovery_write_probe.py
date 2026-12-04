"""Disposable exact-attestation recovery write proof; not production mediation.

Run after native closure and before the first committed recovery assessment.
The canonical source is read by the trusted lab assembler. A separate
attestation login approves only its exact row; the writer cannot self-attest.
Every trial ledger insert is rolled back before the original HTTP workflow.
"""
import json
from datetime import datetime,timezone
from hashlib import sha256
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role
from .wildfire_recovery import _AUTH
from .lifecycle_read_probe import ORG,UNIT,ACTOR

WRITER='aranya_recovery_writer_probe'
ATTESTER='aranya_recovery_attester_probe'
TABLE='wildfire_synthetic_recovery'
ATTEST='recovery_probe_attestations'
GATE='recovery_probe_authority'
FIELDS=('observation_id','organization_id','unit_id','source_digest','execution_digest',
        'closed_by','assessed_by','assessment_kind','note','assessment_digest','recorded_at','simulated')
INSERT='INSERT INTO public.'+TABLE+' ('+','.join(FIELDS)+') VALUES ('+','.join(':'+k for k in FIELDS)+')'
GRANT=text("UPDATE public.forest_recovery_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor")
SCOPE=dict(org=ORG,unit=UNIT,actor=ACTOR,role='FOREST_SCIENCE')

def prepare(owner,observation_id):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.'+TABLE)==0,'Recovery ledger must be empty')
        require(c.execute(text(_AUTH+' FOR SHARE OF a,g,f,o,u'),SCOPE).first() is not None,'Missing recovery grant')
        source=dict(c.execute(text("""SELECT source_digest,execution_digest,closed_by,closed_at,reason
            FROM public.wildfire_synthetic_closures WHERE observation_id=:id AND organization_id=:org
            AND unit_id=:unit AND simulated AND closed_by<>:actor"""),{**SCOPE,'id':observation_id}).mappings().one())
        kind='BASELINE_REQUIRED'
        note='Rollback-only mediated recovery proof'
        canonical=dict(contract='ARANYA-SYNTHETIC-RECOVERY/1',organization_id=ORG,unit_id=UNIT,
            observation_id=observation_id,closure=source,assessed_by=ACTOR,
            assessment_kind=kind,note=note,simulated=True)
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,
            source_digest=source['source_digest'],execution_digest=source['execution_digest'],
            closed_by=source['closed_by'],assessed_by=ACTOR,assessment_kind=kind,note=note,
            assessment_digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),
                ensure_ascii=False).encode()).hexdigest(),recorded_at=datetime.now(timezone.utc).isoformat(),simulated=True)

def install(owner,passwords):
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}' AND assessed_by='{ACTOR}' AND simulated"
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT NOT relrowsecurity FROM pg_class WHERE oid='public.wildfire_synthetic_recovery'::regclass"),'Existing RLS')
        require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",{'t':TABLE})==0,'Existing policy')
        require(scalar(c,"SELECT to_regclass('public.recovery_probe_attestations') IS NULL"),'Attestation table exists')
        require(scalar(c,"SELECT to_regprocedure('public.recovery_probe_authority()') IS NULL"),'Authority function exists')
        for role,password in passwords.items():
            require(role in (WRITER,ATTESTER) and len(password)==48 and all(x in '0123456789abcdef' for x in password),'Invalid fixture credential')
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role exists')
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
        c.exec_driver_sql(f'CREATE TABLE public.{ATTEST} (LIKE public.{TABLE} INCLUDING CONSTRAINTS INCLUDING INDEXES)')
        c.exec_driver_sql(f'REVOKE ALL ON public.{ATTEST} FROM PUBLIC')
        c.exec_driver_sql(f'ALTER TABLE public.{ATTEST} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT ON public.{ATTEST} TO {WRITER},{ATTESTER}')
        c.exec_driver_sql(f'GRANT INSERT ON public.{ATTEST} TO {ATTESTER}')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_attest_read ON public.{ATTEST} FOR SELECT TO {WRITER},{ATTESTER} USING ({scope})')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_attest_insert ON public.{ATTEST} FOR INSERT TO {ATTESTER} WITH CHECK ({scope})')
        # Closed fixture literals only. Reuse the real authorization predicates
        # with explicit schema qualification and hold authority rows until commit.
        query=_AUTH
        for table in ('forest_recovery_grants','forest_context_grants','forest_units','organizations','users'):
            query=query.replace(' '+table+' ',' public.'+table+' ')
        for name,value in SCOPE.items():
            query=query.replace(':'+name,"'"+value+"'")
        c.exec_driver_sql(f"""CREATE FUNCTION public.{GATE}() RETURNS boolean
            LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
            BEGIN PERFORM 1 FROM ({query} FOR SHARE OF a,g,f,o,u) AS authorized;
            RETURN FOUND; END; $$""")
        c.exec_driver_sql(f'REVOKE ALL ON FUNCTION public.{GATE}() FROM PUBLIC')
        c.exec_driver_sql(f'GRANT EXECUTE ON FUNCTION public.{GATE}() TO {WRITER}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT,INSERT ON public.{TABLE} TO {WRITER}')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_read ON public.{TABLE} FOR SELECT TO {WRITER} USING ({scope} AND public.{GATE}())')
        exact=' AND '.join(f'a.{field}={TABLE}.{field}' for field in FIELDS)
        c.exec_driver_sql(f"""CREATE POLICY recovery_probe_insert ON public.{TABLE} FOR INSERT TO {WRITER}
            WITH CHECK ({scope} AND public.{GATE}() AND EXISTS
            (SELECT 1 FROM public.{ATTEST} a WHERE {exact}))""")

def denied(c,row):
    sp=c.begin_nested()
    try:
        c.execute(text(INSERT),row)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected write rejection')
    else:
        sp.rollback()
        raise RuntimeError('Unauthorized recovery insert accepted')

def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f'DROP POLICY recovery_probe_insert ON public.{TABLE}')
        c.exec_driver_sql(f'DROP POLICY recovery_probe_read ON public.{TABLE}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} DISABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'DROP TABLE public.{ATTEST}')
        c.exec_driver_sql(f'DROP FUNCTION public.{GATE}()')
        for role in (WRITER,ATTESTER):
            c.exec_driver_sql(f'DROP OWNED BY {role}')
            c.exec_driver_sql(f'DROP ROLE {role}')
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role retained')
        require(scalar(c,'SELECT count(*) FROM public.'+TABLE)==0,'Trial insert retained')

def probe(owner,observation_id):
    row=prepare(owner,observation_id)
    passwords={role:token_hex(24) for role in (WRITER,ATTESTER)}
    try:
        install(owner,passwords)
    except Exception:
        raise RuntimeError('Recovery mediation fixture setup failed') from None
    engines={}
    checks=0
    try:
        for role,password in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=password),poolclass=NullPool,hide_parameters=True)
        writer,attester=engines[WRITER],engines[ATTESTER]
        with writer.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==WRITER,'Unexpected writer login')
            checks+=1
            denied(c,row);checks+=1
            for statement in (f'INSERT INTO public.{ATTEST} SELECT * FROM public.{ATTEST} WHERE false',
                f'UPDATE public.{TABLE} SET note=note WHERE false',f'DELETE FROM public.{TABLE} WHERE false',
                f'TRUNCATE public.{TABLE}','SELECT * FROM public.wildfire_synthetic_closures',
                'UPDATE public.forest_recovery_grants SET active=false WHERE false','SET ROLE '+ATTESTER):
                expect_sqlstate(c,statement,'42501');checks+=1
        with attester.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==ATTESTER,'Unexpected attester login')
            c.execute(text('INSERT INTO public.'+ATTEST+' ('+','.join(FIELDS)+') VALUES ('+
                ','.join(':'+k for k in FIELDS)+')'),row)
            expect_sqlstate(c,f'INSERT INTO public.{TABLE} SELECT * FROM public.{TABLE} WHERE false','42501')
            checks+=2
        with writer.connect() as c:
            tx=c.begin()
            try:
                for change in ({'assessment_digest':'0'*64},{'source_digest':'0'*64},
                    {'execution_digest':'0'*64},{'assessed_by':'recovery-science-2'},
                    {'note':'Substituted assessment'},{'assessment_kind':'SPECIALIST_REVIEW_REQUIRED'},
                    {'recorded_at':'changed'},{'simulated':False}):
                    denied(c,{**row,**change});checks+=1
                require(c.execute(text(INSERT),row).rowcount==1,'Exact attested write failed')
                require(dict(c.execute(text('SELECT * FROM public.'+TABLE)).mappings().one())==row,'Mediated row differs')
                require(c.execute(text(INSERT+' ON CONFLICT DO NOTHING'),row).rowcount==0,'Duplicate replay')
                checks+=3
                with owner.begin() as contender:
                    identity(contender)
                    contender.execute(text("SET LOCAL lock_timeout='500ms'"))
                    expect_sqlstate(contender,"UPDATE public.forest_recovery_grants SET active=false WHERE organization_id='synthetic-lab' AND unit_id='synthetic-beat' AND user_id='recovery-science'",'55P03')
                    checks+=1
            finally:
                tx.rollback()
        with owner.begin() as c:
            identity(c)
            require(c.execute(GRANT,{**SCOPE,'active':False}).rowcount==1,'Revocation failed')
        try:
            with writer.begin() as c:
                denied(c,row);checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                require(c.execute(GRANT,{**SCOPE,'active':True}).rowcount==1,'Restoration failed')
        return dict(recovery_mediated_write_checks=checks,exact_attestation_required=True,
            authority_lock_verified=True,owner_side_evidence_assembly=True,independent_verifier_runtime=False,
            trial_write_rolled_back=True,production_roles_changed=False)
    finally:
        for engine in engines.values(): engine.dispose()
        cleanup(owner)
