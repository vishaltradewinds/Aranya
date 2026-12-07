"""One-shot restricted-login proof for context and dossier routers in disposable CI.
Not the full application runtime or a production role installation.
"""
import json
from secrets import token_hex
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from .db_security_probe import identity, scalar, require, expect_sqlstate
from .schema_readiness import check_runtime_role

ROLE = 'aranya_dossier_probe'
ORG = 'synthetic-restricted-probe'
UNIT = 'synthetic-beat'
DECOY = 'synthetic-write-decoy'
FIELD = 'restricted-field'
REVIEWER = 'restricted-reviewer'
LOCK_TABLES = ('organizations','users','forest_units','forest_context_grants',
               'forest_dossier_grants','forest_dossier_review_grants')
TABLES = LOCK_TABLES + ('forest_deployment_dossiers','forest_dossier_reviews')


def policy_sql(table):
    if table not in TABLES:
        raise ValueError('Unknown policy table')
    column = 'id' if table == 'organizations' else 'organization_id'
    predicate = f"{column} = '{ORG}'"
    if table == 'forest_units':
        predicate += f" AND id = '{UNIT}'"
    elif table not in ('organizations', 'users'):
        predicate += f" AND unit_id = '{UNIT}'"
    statements = [f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY',
                  f'GRANT SELECT ON public.{table} TO {ROLE}',
                  f'CREATE POLICY {ROLE}_read ON public.{table} FOR SELECT TO {ROLE} USING ({predicate})']
    if table in LOCK_TABLES:
        # PostgreSQL requires UPDATE privilege on at least one column for row locks.
        # This fixed-value column confers no grant, identity or jurisdiction write.
        statements += [f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)',
                       f'GRANT UPDATE (probe_lock_marker) ON public.{table} TO {ROLE}',
                       f'CREATE POLICY {ROLE}_lock ON public.{table} FOR UPDATE TO {ROLE} USING ({predicate}) WITH CHECK ({predicate})']
    else:
        statements += [f'GRANT INSERT ON public.{table} TO {ROLE}',
                       f'CREATE POLICY {ROLE}_insert ON public.{table} FOR INSERT TO {ROLE} WITH CHECK ({predicate})']
        if table == 'forest_deployment_dossiers':
            statements += [f'GRANT UPDATE (review_requested_at) ON public.{table} TO {ROLE}',
                           f'CREATE POLICY {ROLE}_request ON public.{table} FOR UPDATE TO {ROLE} USING ({predicate}) WITH CHECK ({predicate})']
    return statements


def install(engine, password):
    require(len(password)==48 and all(x in '0123456789abcdef' for x in password),'Invalid ephemeral credential')
    with engine.begin() as c:
        identity(c)
        try:
            check_runtime_role(c)
        except RuntimeError as exc:
            require(str(exc)=='Managed runtime database role is not permitted','Unexpected role-gate rejection')
        else:
            raise RuntimeError('Owner login passed managed role gate')
        require(scalar(c,"SELECT count(*) FROM public.organizations")==1,'Expected original synthetic lab only')
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':ROLE})==0,'Probe role already exists')
        for table in TABLES:
            require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:table)',{'table':'public.'+table}),'Existing RLS must not be replaced')
            require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:table",{'table':table})==0,'Existing policies must not be replaced')
        p={'org':ORG,'unit':UNIT}
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Restricted synthetic tenant','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Restricted synthetic beat','BEAT',true)"),p)
        for user,role,grant in ((FIELD,'FOREST_FIELD','forest_dossier_grants'),(REVIEWER,'FOREST_SUPERVISOR','forest_dossier_review_grants')):
            q={**p,'user':user,'role':role}
            c.execute(text('INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,now())'),q)
            c.execute(text('INSERT INTO public.forest_context_grants(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:user,true)'),q)
            c.execute(text(f'INSERT INTO public.{grant}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:user,true)'),q)
        # Same-tenant second beat with valid application grants and a draft.
        # The database login must remain confined to the original beat.
        q={'org':ORG,'unit':DECOY,'field':FIELD,'reviewer':REVIEWER}
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Restricted decoy beat','BEAT',true)"),q)
        for user,grant in ((FIELD,'forest_dossier_grants'),(REVIEWER,'forest_dossier_review_grants')):
            params={**q,'user':user}
            c.execute(text('INSERT INTO public.forest_context_grants(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:user,true)'),params)
            c.execute(text(f'INSERT INTO public.{grant}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:user,true)'),params)
        c.execute(text("""INSERT INTO public.forest_deployment_dossiers
            (organization_id,unit_id,id,submitted_by,request_key,payload,digest,created_at,review_requested_at)
            VALUES (:org,:unit,'decoy-dossier',:field,'decoy','{}',repeat('a',64),'time',NULL)"""),q)
        # Closed role name and generated hex only; suppress driver error details upstream.
        c.exec_driver_sql(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.execute(text(f'GRANT CONNECT ON DATABASE aranya_lab TO {ROLE}'))
        c.execute(text(f'GRANT USAGE ON SCHEMA public TO {ROLE}'))
        for table in TABLES:
            for statement in policy_sql(table):
                c.execute(text(statement))


def probe_revocation(owner, restricted, client, base, field_headers, reviewer_headers):
    """Prove the real dossier authorization query locks grants using a restricted login.

    Owner mutations are confined to the synthetic disposable fixture. A stale
    application token is deliberately reused after each committed revocation.
    """
    from .deployment_dossier import _AUTH
    from .dossier_review import AUTH
    cases = (
        ('forest_dossier_grants', FIELD, 'FOREST_FIELD', _AUTH,
         ' FOR SHARE OF d,g,f,o,u', '/dossiers', field_headers),
        ('forest_dossier_review_grants', REVIEWER, 'FOREST_SUPERVISOR', AUTH,
         ' FOR SHARE OF r,g,f,o,u', '/dossier-review', reviewer_headers),
    )
    checks = 0
    for table, actor, role, query, lock, path, headers in cases:
        p = dict(org=ORG, unit=UNIT, actor=actor, role=role)
        predicate = 'organization_id=:org AND unit_id=:unit AND user_id=:actor'
        update = text(f'UPDATE public.{table} SET active=:active WHERE '+predicate)
        with restricted.begin() as holder:
            check_runtime_role(holder)
            require(holder.execute(text(query+lock), p).first() is not None,
                    'Restricted authorization lock unavailable')
            checks += 1
            with owner.begin() as contender:
                identity(contender)
                contender.execute(text("SET LOCAL lock_timeout='500ms'"))
                # The helper takes SQL with closed fixture constants only.
                statement = (f"UPDATE public.{table} SET active=false WHERE "
                             f"organization_id='{ORG}' AND unit_id='{UNIT}' AND user_id='{actor}'")
                expect_sqlstate(contender, statement, '55P03')
                checks += 1
        # Lock has been released; revoke in a separate committed transaction.
        with owner.begin() as c:
            identity(c)
            require(c.execute(update, {**p, 'active':False}).rowcount==1,
                    'Revocation did not affect exactly one fixture grant')
        checks += 1
        try:
            require(client.get(base+path, headers=headers).status_code==404,
                    'Stale token retained revoked action access')
            checks += 1
            with restricted.begin() as c:
                require(c.execute(text(query+lock),p).first() is None,
                        'Revoked grant still authorizes transaction')
                checks += 1
        finally:
            with owner.begin() as c:
                identity(c)
                require(c.execute(update,{**p,'active':True}).rowcount==1,
                        'Synthetic grant restoration failed')
        require(client.get(base+path,headers=headers).status_code==200,
                'Restored fixture grant did not recover access')
        checks += 1
    return checks


def probe(engine, owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal, Role, issue_token
    from .forest_context import make_forest_router
    from .deployment_dossier import make_dossier_router
    from .dossier_review import make_dossier_review_router
    checks=0
    with engine.begin() as c:
        check_runtime_role(c)
        require(tuple(c.execute(text('SELECT current_database(),current_user,session_user')).one())==('aranya_lab',ROLE,ROLE),'Not a restricted login')
        require(scalar(c,'SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolinherit OR rolreplication) FROM pg_roles WHERE rolname=current_user'),'Unsafe login flags')
        require(scalar(c,"SELECT NOT pg_has_role(current_user,'aranya_lab','MEMBER')"),'Owner role membership')
        require(scalar(c,"SELECT NOT has_schema_privilege(current_user,'public','CREATE')"),'Schema creation privilege')
        require(scalar(c,'SELECT count(*) FROM public.organizations')==1,'Tenant leak')
        require(scalar(c,'SELECT organization_id FROM public.forest_units WHERE id=:unit',{'unit':UNIT})==ORG,'Unit collision leak')
        require(scalar(c,'SELECT count(*) FROM public.users')==2,'Identity visibility leak')
        require(scalar(c,"SELECT count(*) FROM public.forest_units WHERE organization_id='synthetic-lab'")==0,'Cross-tenant visibility')
        checks+=8
        q={'unit':DECOY}
        for table in ('forest_context_grants','forest_dossier_grants','forest_dossier_review_grants','forest_deployment_dossiers','forest_dossier_reviews'):
            require(scalar(c,f'SELECT count(*) FROM public.{table} WHERE unit_id=:unit',q)==0,'Same-tenant write scope disclosure')
            checks+=1
        require(scalar(c,'SELECT count(*) FROM public.forest_units WHERE id=:unit',q)==0,'Decoy beat visible')
        require(c.execute(text("UPDATE public.forest_deployment_dossiers SET review_requested_at='forbidden' WHERE unit_id=:unit"),q).rowcount==0,'Decoy update succeeded')
        checks+=2
        for statement,code in (
            ('SET ROLE aranya_lab','42501'),
            ('UPDATE public.users SET role=role WHERE false','42501'),
            ('UPDATE public.forest_context_grants SET active=false WHERE false','42501'),
            ('UPDATE public.forest_dossier_grants SET active=false WHERE false','42501'),
            ('UPDATE public.forest_units SET probe_lock_marker=true','23514'),
            ('DELETE FROM public.forest_deployment_dossiers WHERE false','42501'),
            ('UPDATE public.forest_deployment_dossiers SET payload=payload WHERE false','42501'),
            ('SELECT * FROM public.virtual_signed_events','42501'),
            ('ALTER TABLE public.forest_deployment_dossiers DISABLE ROW LEVEL SECURITY','42501'),
            ('CREATE TABLE public.restricted_probe_forbidden(id integer)','42501'),
            ("INSERT INTO public.forest_deployment_dossiers VALUES ('synthetic-lab','synthetic-beat','wrong','field','wrong','{}',repeat('a',64),'time',NULL)",'42501'),
            (f"INSERT INTO public.forest_deployment_dossiers VALUES ('{ORG}','{DECOY}','wrong-beat','{FIELD}','wrong','{{}}',repeat('a',64),'time',NULL)",'42501'),
            (f"INSERT INTO public.forest_dossier_reviews VALUES ('{ORG}','{DECOY}','decoy-dossier','{REVIEWER}',repeat('a',64),'RETURN_FOR_CORRECTION','Forbidden','time')",'42501'),
        ):
            expect_sqlstate(c,statement,code); checks+=1
    app=FastAPI()
    app.include_router(make_forest_router(engine))
    app.include_router(make_dossier_router(engine,simulation=True))
    app.include_router(make_dossier_review_router(engine,simulation=True))
    base='/api/v1/forest/units/'+UNIT
    def auth(user,role,org=ORG):
        return {'Authorization':'Bearer '+issue_token(Principal(user,org,role),expires_minutes=5)}
    field=auth(FIELD,Role.FOREST_FIELD); reviewer=auth(REVIEWER,Role.FOREST_SUPERVISOR)
    with TestClient(app) as client:
        def call(method,path,h,status,body=None):
            response=client.request(method,base+path,headers=h,json=body)
            require(response.status_code==status,'Restricted API unexpected status: '+method+' '+path)
            return response.json()
        require(call('GET','/context',field,200)['name']=='Restricted synthetic beat','Wrong context')
        call('GET','/context',auth('field',Role.FOREST_FIELD,'synthetic-lab'),404)
        other='/api/v1/forest/units/'+DECOY
        require(client.get(other+'/context',headers=field).status_code==404,'Decoy context accessible')
        require(client.post(other+'/dossiers',headers=field,json=dict(request_key='forbidden',virtual_site='VIRTUAL-DECOY',purpose='Denied',virtual_sets=1)).status_code==404,'Decoy create accessible')
        require(client.post(other+'/dossiers/decoy-dossier/request-review',headers=field,json=dict(digest='a'*64)).status_code==404,'Decoy request accessible')
        require(client.get(other+'/dossier-review',headers=reviewer).status_code==404,'Decoy review queue accessible')
        require(client.post(other+'/dossier-review/decoy-dossier',headers=reviewer,json=dict(digest='a'*64,decision='RETURN_FOR_CORRECTION',reason='Denied')).status_code==404,'Decoy review accessible')
        draft=call('POST','/dossiers',field,201,dict(request_key='restricted-proof',virtual_site='VIRTUAL-PROBE',purpose='Restricted login proof',virtual_sets=1))
        require(draft['phase']=='DRAFT' and draft['physical_activation_authorized'] is False,'Unexpected dossier authority')
        require(call('POST','/dossiers',field,200,dict(request_key='restricted-proof',virtual_site='VIRTUAL-PROBE',purpose='Restricted login proof',virtual_sets=1))['id']==draft['id'],'Replay mismatch')
        require(call('POST','/dossiers/'+draft['id']+'/request-review',field,200,dict(digest=draft['digest']))['review_requested'],'Review request not recorded')
        call('GET','/dossier-review',field,403)
        require(len(call('GET','/dossier-review',reviewer,200)['items'])==1,'Review queue mismatch')
        decision=call('POST','/dossier-review/'+draft['id'],reviewer,201,dict(digest=draft['digest'],decision='READY_FOR_SYNTHETIC_ASSESSMENT',reason='Restricted synthetic proof'))
        require(decision['phase']=='DRAFT' and decision['physical_activation_authorized'] is False,'Unexpected review authority')
        require(call('GET','/dossier-review',reviewer,200)['items']==[],'Review still pending')
        revocation_checks=probe_revocation(owner,engine,client,base,field,reviewer)
    return {'concurrent_revocation_checks':revocation_checks,'restricted_login_sql_checks':checks,'restricted_api_checks':14,'managed_role_gate_checks':2,'runtime_profile':'CONTEXT_DOSSIER_ONLY','synthetic':True}



# Disposable proof: PostgreSQL authenticates each actor directly. The mapping
# is closed test data, not a provisioner, production credential store or API
# identity router. No user-controlled GUC or SET ROLE participates.
ACTOR_LOGINS = {
    'aranya_probe_field': (FIELD, 'FOREST_FIELD'),
    'aranya_probe_reviewer': (REVIEWER, 'FOREST_SUPERVISOR'),
}


def actor_policy_sql(login):
    if login not in ACTOR_LOGINS:
        raise ValueError('Unknown actor login')
    actor, role = ACTOR_LOGINS[login]
    is_field = actor == FIELD
    grant_table = 'forest_dossier_grants' if is_field else 'forest_dossier_review_grants'
    scope = f"organization_id='{ORG}' AND unit_id='{UNIT}'"
    # Each role can see only its own current authorization rows.
    visible = {
        'organizations': f"id='{ORG}'",
        'users': f"organization_id='{ORG}' AND id='{actor}'",
        'forest_units': f"organization_id='{ORG}' AND id='{UNIT}'",
        'forest_context_grants': scope+f" AND user_id='{actor}'",
        grant_table: scope+f" AND user_id='{actor}'",
    }
    statements = []
    for table, pred in visible.items():
        statements.extend((f'GRANT SELECT ON public.{table} TO {login}',
            f'CREATE POLICY {login}_read ON public.{table} FOR SELECT TO {login} USING ({pred})'))
    active = (f"EXISTS (SELECT 1 FROM public.{grant_table} a "
              "JOIN public.forest_context_grants g ON (g.organization_id,g.unit_id,g.user_id)=(a.organization_id,a.unit_id,a.user_id) "
              "JOIN public.users u ON u.id=a.user_id AND u.organization_id=a.organization_id "
              "JOIN public.forest_units f ON (f.organization_id,f.id)=(a.organization_id,a.unit_id) "
              "JOIN public.organizations o ON o.id=a.organization_id "
              f"WHERE a.organization_id='{ORG}' AND a.unit_id='{UNIT}' AND a.user_id='{actor}' "
              f"AND u.role='{role}' AND o.org_type='FOREST_DEPARTMENT' "
              "AND a.active AND g.active AND u.active AND f.active)")
    dossier_scope = scope+(f" AND submitted_by='{actor}'" if is_field else
                           f" AND submitted_by<>'{actor}' AND review_requested_at IS NOT NULL")
    dossier_scope += ' AND '+active
    statements.extend((f'GRANT SELECT ON public.forest_deployment_dossiers TO {login}',
        f'CREATE POLICY {login}_read ON public.forest_deployment_dossiers FOR SELECT TO {login} USING ({dossier_scope})'))
    if is_field:
        statements.extend((f'GRANT INSERT ON public.forest_deployment_dossiers TO {login}',
            f'CREATE POLICY {login}_insert ON public.forest_deployment_dossiers FOR INSERT TO {login} WITH CHECK ({dossier_scope} AND review_requested_at IS NULL)'))
    else:
        review_scope = scope+f" AND reviewed_by='{actor}' AND "+active
        review_scope += (" AND EXISTS (SELECT 1 FROM public.forest_deployment_dossiers d "
                         "WHERE (d.organization_id,d.unit_id,d.id)=(forest_dossier_reviews.organization_id,forest_dossier_reviews.unit_id,forest_dossier_reviews.dossier_id) "
                         "AND d.digest=forest_dossier_reviews.digest "
                         f"AND d.submitted_by<>'{actor}' AND d.review_requested_at IS NOT NULL)")
        statements.extend((f'GRANT SELECT, INSERT ON public.forest_dossier_reviews TO {login}',
            f'CREATE POLICY {login}_read ON public.forest_dossier_reviews FOR SELECT TO {login} USING ({review_scope})',
            f'CREATE POLICY {login}_insert ON public.forest_dossier_reviews FOR INSERT TO {login} WITH CHECK ({review_scope})'))
    return statements


def actor_lock_policy_sql(login):
    """Narrow privileges required by existing API row locks, disposable only."""
    if login not in ACTOR_LOGINS:
        raise ValueError('Unknown actor login')
    statements = []
    for statement in actor_policy_sql(login):
        if not statement.startswith(f'CREATE POLICY {login}_read ON public.'):
            continue
        table = statement.split(' ON public.',1)[1].split(' ',1)[0]
        if table not in LOCK_TABLES:
            continue
        predicate = statement.split(' USING (',1)[1][:-1]
        statements.extend((f'GRANT UPDATE (probe_lock_marker) ON public.{table} TO {login}',
            f'CREATE POLICY {login}_lock ON public.{table} FOR UPDATE TO {login} USING ({predicate}) WITH CHECK ({predicate})'))
    # Both routes lock the dossier itself FOR UPDATE. The existing immutable
    # evidence trigger allows only the first null-to-timestamp transition.
    # The reviewer sees requested dossiers only, so its lock privilege cannot
    # change their timestamp. No other dossier columns can be changed.
    dossier = next(s for s in actor_policy_sql(login)
        if s.startswith(f'CREATE POLICY {login}_read ON public.forest_deployment_dossiers '))
    predicate = dossier.split(' USING (',1)[1][:-1]
    statements.extend((f'GRANT UPDATE (review_requested_at) ON public.forest_deployment_dossiers TO {login}',
        f'CREATE POLICY {login}_request_lock ON public.forest_deployment_dossiers FOR UPDATE TO {login} USING ({predicate}) WITH CHECK ({predicate})'))
    return statements


def probe_actor_api(owner, passwords):
    """Use existing routers with dedicated restricted engines; no live API routing."""
    from .department_dossier import make_department_dossier_app
    from fastapi.testclient import TestClient
    from .auth import Principal, Role, issue_token
    from .deployment_dossier import make_dossier_router
    from .site_design_api import make_site_design_router
    from .hierarchy_bom import EQUIPMENT_FUNCTIONS
    from .dossier_review import make_dossier_review_router
    from .forest_context import make_forest_router
    from contextlib import ExitStack
    base='/api/v1/forest/units/'+UNIT
    other='/api/v1/forest/units/'+DECOY
    field={'Authorization':'Bearer '+issue_token(Principal(FIELD,ORG,Role.FOREST_FIELD),expires_minutes=5)}
    reviewer={'Authorization':'Bearer '+issue_token(Principal(REVIEWER,ORG,Role.FOREST_SUPERVISOR),expires_minutes=5)}
    checks=0
    with owner.begin() as c:
        identity(c)
        for login in ACTOR_LOGINS:
            for statement in actor_lock_policy_sql(login):
                c.execute(text(statement))
    with ExitStack() as stack:
        clients={}
        engines={}
        for login,(actor,role) in ACTOR_LOGINS.items():
            db=create_engine(owner.url.set(username=login,password=passwords[login]),hide_parameters=True,pool_size=1,max_overflow=0,pool_pre_ping=True)
            stack.callback(db.dispose)
            engines[actor]=db
            app=make_department_dossier_app(db,actor=Principal(actor,ORG,Role(role)),login=login,simulation=True)
            clients[actor]=stack.enter_context(TestClient(app))
        fc,rc=clients[FIELD],clients[REVIEWER]
        def call(client,method,path,h,status,body=None):
            response=client.request(method,path,headers=h,json=body)
            require(response.status_code==status,'Actor API unexpected status '+method+' '+path)
            return response.json()
        call(fc,'GET',base+'/context',field,200)
        call(rc,'GET',base+'/context',reviewer,200)
        call(fc,'GET',base+'/context',reviewer,404)
        call(rc,'GET',base+'/context',field,404)
        call(fc,'GET',other+'/context',field,404)
        call(rc,'GET',other+'/context',reviewer,404)
        checks+=6
        for client,headers,opposite in ((fc,field,'/dossier-review'),(rc,reviewer,'/dossiers')):
            for path in ('/api/v1/lots','/api/v1/ai/understand','/docs','/openapi.json',base+opposite):
                require(client.get(path,headers=headers).status_code==404,'Unexpected departmental route')
                require(client.post(path,headers=headers,json={}).status_code==404,'Unexpected departmental mutation route')
                checks+=2
        # The same actor-bound login must mediate planning and export.
        # Exact synthetic arithmetic; no new site, hardware or authority.
        equipment=[dict(function=k,quantity=0,existing_quantity=0) for k in EQUIPMENT_FUNCTIONS]
        equipment[0]=dict(function='EQ01',quantity=2,existing_quantity=1,watts_per_unit=10.0,
            hours_per_day=12.0,unit_cost_inr=1000.0,annual_maintenance_inr_per_unit=100.0)
        inputs=dict(site_reference='VIRTUAL-ACTOR',input_basis='SYNTHETIC_SCENARIO',equipment=equipment,
            conversion_efficiency=0.8,autonomy_days=2.0,battery_usable_fraction=0.5,
            battery_derating_fraction=0.8,battery_nominal_voltage_v=12.0)
        plan=call(fc,'POST',base+'/site-design',field,200,inputs)
        require(plan['battery_rated_ah']==125 and plan['persisted'] is False and
            plan['physical_activation_authorized'] is False and plan['procurement_authorized_inr']==0,
            'Unexpected restricted design result')
        call(fc,'POST',other+'/site-design',field,404,inputs)
        # Supervisor role is eligible for dossier submission, but the field
        # login cannot see the reviewer's identity or grant. Denial is scoped.
        call(fc,'POST',base+'/site-design',reviewer,404,inputs)
        checks+=3
        prepared=dict(profile='central-dry',budget_inr=2200000)
        preview=call(fc,'POST',base+'/site-design/preparedness',field,200,prepared)
        require(preview['result']['cost_inr']==2000000 and preview['persisted'] is False and
            preview['independently_verified'] is False and preview['procurement_authorized_inr']==0 and
            preview['physical_activation_authorized'] is False,'Restricted preparedness result mismatch')
        call(fc,'POST',other+'/site-design/preparedness',field,404,prepared)
        call(fc,'POST',base+'/site-design/preparedness',reviewer,404,prepared)
        call(rc,'POST',base+'/site-design/preparedness',reviewer,404,prepared)
        call(fc,'POST',base+'/site-design/preparedness',field,422,{**prepared,'authorises_dispatch':True})
        checks+=5
        ecology=dict(fixture='soil-stock')
        ecological=call(fc,'POST',base+'/site-design/ecology',field,200,ecology)
        require(abs(ecological['report']['result']['stock_tC_per_ha']-42.12)<1e-9 and
            ecological['persisted'] is False and ecological['report']['credit_eligible'] is False and
            ecological['external_transfer_authorized'] is False,'Restricted ecological result mismatch')
        call(fc,'POST',other+'/site-design/ecology',field,404,ecology)
        call(fc,'POST',base+'/site-design/ecology',reviewer,404,ecology)
        call(rc,'POST',base+'/site-design/ecology',reviewer,404,ecology)
        call(fc,'POST',base+'/site-design/ecology',field,422,{**ecology,'external_transfer_authorized':True})
        checks+=5
        body=dict(request_key='actor-api-proof',virtual_site='VIRTUAL-ACTOR',purpose='Synthetic identity proof',virtual_sets=1,
            engineering_input=inputs,engineering_input_sha256=plan['input_sha256'])
        call(fc,'POST',base+'/dossiers',field,409,{**body,'engineering_input_sha256':'0'*64})
        draft=call(fc,'POST',base+'/dossiers',field,201,body)
        design_path='/'+draft['id']+'/engineering-export'
        exported=call(fc,'GET',base+'/dossiers'+design_path,field,200)
        require(exported['engineering']==draft['payload']['engineering'] and
            exported['dossier_sha256']==draft['digest'] and exported['procurement_authorized_inr']==0,
            'Restricted design export mismatch')
        call(fc,'GET',other+'/dossiers'+design_path,field,404)
        call(rc,'GET',base+'/dossier-review'+design_path,reviewer,404)
        checks+=4
        require(call(fc,'POST',base+'/dossiers',field,200,body)['id']==draft['id'],'Actor replay mismatch')
        # A forged field-role token with the reviewer identity cannot reach
        # the underlying field grant through the field connection.
        forged={'Authorization':'Bearer '+issue_token(Principal(REVIEWER,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        call(fc,'POST',base+'/dossiers',forged,404,body)
        call(fc,'POST',other+'/dossiers',field,404,body)
        require(call(fc,'POST',base+'/dossiers/'+draft['id']+'/request-review',field,200,dict(digest=draft['digest']))['review_requested'],'Review request missing')
        checks+=5
        independent=call(rc,'GET',base+'/dossier-review'+design_path,reviewer,200)
        require(independent==exported,'Independent export mismatch')
        call(rc,'GET',other+'/dossier-review'+design_path,reviewer,404)
        checks+=2
        queue=call(rc,'GET',base+'/dossier-review',reviewer,200)
        require(any(x['id']==draft['id'] for x in queue['items']),'Actor review queue missing draft')
        review_body=dict(digest=draft['digest'],decision='RETURN_FOR_CORRECTION',reason='Synthetic actor proof')
        call(rc,'POST',other+'/dossier-review/'+draft['id'],reviewer,404,review_body)
        decision=call(rc,'POST',base+'/dossier-review/'+draft['id'],reviewer,201,review_body)
        require(decision['reviewed_by']==REVIEWER and not decision['physical_activation_authorized'],'Review authority mismatch')
        require(call(rc,'POST',base+'/dossier-review/'+draft['id'],reviewer,200,review_body)['reviewed_by']==REVIEWER,'Review replay mismatch')
        require(not any(x['id']==draft['id'] for x in call(rc,'GET',base+'/dossier-review',reviewer,200)['items']),'Reviewed dossier remains queued')
        checks+=5
        # Verify the reviewer cannot use its row-lock grant to mutate an
        # already requested timestamp. The migration 0013 trigger rejects it.
        with engines[REVIEWER].begin() as c:
            expect_sqlstate(c,f"UPDATE public.forest_deployment_dossiers SET review_requested_at='forbidden' WHERE id='{draft['id']}'",'23514')
        checks+=1
        # Exercise repeated pooled sessions without any identity override.
        for actor,db in engines.items():
            with db.begin() as c:
                c.execute(text("SELECT set_config('aranya.actor','wrong',true)"))
                require(scalar(c,'SELECT id FROM public.users')==actor,'Unexpected actor')
            with db.begin() as c:
                require(scalar(c,'SELECT id FROM public.users')==actor,'Pooled identity changed')
                require(scalar(c,"SELECT coalesce(current_setting('aranya.actor',true),'')")=='','Transaction setting leaked')
            checks+=3
    return checks


def probe_actor_logins(owner):
    from hashlib import sha256
    passwords = {login: token_hex(24) for login in ACTOR_LOGINS}
    digest = sha256(b'{}').hexdigest()
    with owner.begin() as c:
        identity(c)
        for login, password in passwords.items():
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':login})==0,'Actor login already exists')
            c.exec_driver_sql(f"CREATE ROLE {login} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.execute(text(f'GRANT CONNECT ON DATABASE aranya_lab TO {login}'))
            c.execute(text(f'GRANT USAGE ON SCHEMA public TO {login}'))
            for statement in actor_policy_sql(login):
                c.execute(text(statement))
        # Owner seeds a requested draft to test the independent review insert.
        c.execute(text("""INSERT INTO public.forest_deployment_dossiers
            (organization_id,unit_id,id,submitted_by,request_key,payload,digest,created_at,review_requested_at)
            VALUES (:org,:unit,'actor-review-fixture',:actor,'actor-review-fixture','{}',:digest,'time','time')"""),
            dict(org=ORG,unit=UNIT,actor=FIELD,digest=digest))
    checks = 0
    for login,(actor,role) in ACTOR_LOGINS.items():
        db=create_engine(owner.url.set(username=login,password=passwords[login]),hide_parameters=True)
        try:
            with db.connect() as c:
                tx=c.begin()
                try:
                    check_runtime_role(c)
                    require(scalar(c,'SELECT session_user')==login,'Wrong actor login')
                    require(scalar(c,'SELECT id FROM public.users')==actor,'Actor identity not bound')
                    require(scalar(c,'SELECT role FROM public.users')==role,'Actor role not bound')
                    checks+=3
                    for other in (ROLE, *(name for name in ACTOR_LOGINS if name!=login)):
                        expect_sqlstate(c,'SET ROLE '+other,'42501')
                        checks+=1
                    c.execute(text("SELECT set_config('aranya.actor',:actor,true)"),{'actor':REVIEWER if actor==FIELD else FIELD})
                    require(scalar(c,'SELECT id FROM public.users')==actor,'Caller setting altered actor scope')
                    checks+=1
                    insert_dossier = """INSERT INTO public.forest_deployment_dossiers
                        (organization_id,unit_id,id,submitted_by,request_key,payload,digest,created_at)
                        VALUES ('{org}','{unit}','actor-field-fixture','{actor}','actor-field-fixture','{{}}','{digest}','time')"""
                    insert_review = """INSERT INTO public.forest_dossier_reviews
                        (organization_id,unit_id,dossier_id,reviewed_by,digest,decision,reason,reviewed_at)
                        VALUES ('{org}','{unit}','actor-review-fixture','{actor}','{digest}','RETURN_FOR_CORRECTION','Synthetic actor proof','time')"""
                    def statement(template, who, checksum=digest):
                        return template.format(org=ORG,unit=UNIT,actor=who,digest=checksum)
                    if actor==FIELD:
                        expect_sqlstate(c,statement(insert_dossier,REVIEWER),'42501')
                        expect_sqlstate(c,statement(insert_review,REVIEWER),'42501')
                        require(c.execute(text(statement(insert_dossier,FIELD))).rowcount==1,'Field insert denied')
                        checks+=3
                    else:
                        expect_sqlstate(c,statement(insert_dossier,FIELD),'42501')
                        expect_sqlstate(c,statement(insert_review,FIELD),'42501')
                        expect_sqlstate(c,statement(insert_review,REVIEWER,'b'*64),'42501')
                        require(c.execute(text(statement(insert_review,REVIEWER))).rowcount==1,'Reviewer insert denied')
                        checks+=4
                finally:
                    tx.rollback()
        finally:
            db.dispose()
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM public.forest_deployment_dossiers WHERE id='actor-field-fixture'")==0,'Field proof not rolled back')
        require(scalar(c,"SELECT count(*) FROM public.forest_dossier_reviews WHERE dossier_id='actor-review-fixture'")==0,'Review proof not rolled back')
        checks+=2
    # Roles and seed are destroyed with the isolated CI volume, as with I4b.
    return checks, probe_actor_api(owner,passwords)


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    password=token_hex(24)
    restricted=None
    try:
        install(engine,password)
        url=make_url(RUNTIME.database_url).set(username=ROLE,password=password)
        restricted=create_engine(url,hide_parameters=True,pool_pre_ping=True)
        result=probe(restricted,engine)
        result['actor_login_checks'],result['actor_api_checks']=probe_actor_logins(engine)
    except Exception as exc:
        # Only controlled frame coordinates and exception type, never exception
        # text, SQL parameters, credentials, or arbitrary traceback contents.
        from traceback import extract_tb
        frames=[{'function':frame.name,'line':frame.lineno}
            for frame in extract_tb(exc.__traceback__)
            if frame.filename.endswith('/restricted_runtime_probe.py')]
        print(json.dumps({'failure_type':type(exc).__name__,'probe_frames':frames},sort_keys=True),flush=True)
        raise RuntimeError('Restricted login acceptance failed; inspect guarded stage separately') from None
    finally:
        if restricted is not None: restricted.dispose()
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
