"""Headless Chromium acceptance against the disposable native lab.
No screenshots, traces, token logs, external sites or production credentials.
"""
import json
import subprocess
from playwright.sync_api import sync_playwright, expect

WEB = 'http://127.0.0.1:3000/forest'
API = 'http://127.0.0.1:8000'
UNIT = 'synthetic-beat'
BASE = '/api/v1/forest/units/' + UNIT


def lab_tokens():
    # Mint only short-lived tokens for the existing explicitly synthetic fixture.
    script = """
import json
from sqlalchemy import text
from app.db import RUNTIME,engine
from app.auth import Principal,Role,issue_token
from app.lab_demo import USERS,ORG,require
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Isolated lab required')
with engine.connect() as c:
    require(tuple(c.execute(text('SELECT current_database(),current_user')).one())==('aranya_lab','aranya_lab'),'Wrong database')
    USERS={**USERS,'incident-opener':Role.FOREST_SUPERVISOR,'incident-closer':Role.FOREST_SUPERVISOR,'recovery-science':Role.FOREST_SCIENCE}
    for user,role in USERS.items():
        require(c.execute(text('SELECT 1 FROM users WHERE id=:u AND organization_id=:o AND role=:r AND active=true'),dict(u=user,o=ORG,r=role.value)).first(),'Fixture missing')
print(json.dumps({u:issue_token(Principal(u,ORG,r),expires_minutes=10) for u,r in USERS.items()}))
"""
    result = subprocess.run(['docker','compose','-f','compose.lab.yml','exec','-T','api','python','-c',script],
                            capture_output=True,text=True,check=True,timeout=30)
    tokens = json.loads(result.stdout)
    if set(tokens) != {'field','it','reviewer','incident-opener','incident-closer','recovery-science'}:
        raise RuntimeError('Unexpected fixture identities')
    return tokens


def connected(page, token, mode, unit=UNIT):
    page.get_by_label('Unit identifier').fill(unit)
    page.get_by_label('Lab access token').fill(token)
    page.locator('main form select').select_option(mode)
    page.get_by_role('button',name='Connect',exact=True).click()
    expect(page.get_by_role('heading',name='Synthetic beat',exact=True)).to_be_visible()
    expect(page.get_by_role('button',name='↻ Refresh',exact=True)).to_be_enabled()


def disconnected(page):
    # Check the actual session transition and retained scoped content separately.
    # Diagnostics contain booleans and counts only, never input values.
    stage='disconnect click'
    try:
        with page.expect_navigation(wait_until='load'):
            page.locator('[data-session-disconnect="true"]').click()
        stage='disconnected session state'
        expect(page.locator('main[data-session-state="disconnected"]')).to_be_visible()
        stage='login form restored'
        expect(page.locator('[data-session-login="true"]')).to_be_visible()
        stage='credential cleared'
        expect(page.locator('#forest-lab-token')).to_have_value('')
        stage='scoped data removed'
        counts=page.locator('main').evaluate("""el => ({
          context: [...el.querySelectorAll('h2')].filter(h=>h.textContent.trim()==='Synthetic beat').length,
          device: el.textContent.includes('lab-weather-01'),
          equipment: el.querySelectorAll('[aria-label="Synthetic equipment reception status"]').length,
          gateway: el.querySelectorAll('[data-gateway-workspace]').length,
          specialist: el.querySelectorAll('[data-specialist-workspace]').length,
          readiness: el.querySelectorAll('[data-readiness-workspace]').length,
          dossiers: el.querySelectorAll('[data-dossier-id]').length,
          candidate: el.querySelectorAll('[data-reviewed-candidates]').length,
          manual: el.textContent.includes('browser-manual-acceptance'),
          incidentLifecycle: el.querySelectorAll('[data-incident-lifecycle]').length,
          planning: el.querySelectorAll('[aria-label="ASU engineering planning"]').length,
          preparedness: el.querySelectorAll('[aria-label="Synthetic wildfire preparedness planning"]').length,
          ecology: el.querySelectorAll('[aria-label="Synthetic ecological research"]').length,
          disconnect: el.querySelectorAll('[data-session-disconnect]').length,
          credentialEmpty: el.querySelector('#forest-lab-token')?.value===''
        })""")
        print('Disconnect cleanup counts: '+json.dumps(counts),flush=True)
        if counts!={'context':0,'device':False,'equipment':0,'gateway':0,'specialist':0,'readiness':0,'dossiers':0,'candidate':0,'manual':False,'incidentLifecycle':0,'planning':0,'preparedness':0,'ecology':0,'disconnect':0,'credentialEmpty':True}:
            raise RuntimeError('Scoped content retained')
    except Exception:
        print('Disconnect acceptance failed at: '+stage,flush=True)
        raise RuntimeError('Disconnect cleanup failed') from None


def device(page, role):
    return page.get_by_role('region',name='Scoped equipment and measurements').locator('[data-equipment-key="lab-'+role+'"]')


def assert_no_token_storage(page, tokens):
    # Do not include token values in assertion failures.
    found = page.evaluate("""tokens => {
      const values = [...Object.values(localStorage), ...Object.values(sessionStorage), document.cookie];
      return values.some(value => tokens.some(token => value.includes(token)));
    }""",list(tokens.values()))
    if found: raise RuntimeError('Credential persisted in browser storage')



def set_preparedness_grant(active):
    # Only the existing disposable fixture; compare expected state before mutation.
    script = """
from sqlalchemy import text
from app.db import RUNTIME,engine
from app.lab_demo import ORG,require
import sys
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Isolated lab required')
active=sys.argv[1]=='true'
with engine.begin() as c:
    require(tuple(c.execute(text('SELECT current_database(),current_user')).one())==('aranya_lab','aranya_lab'),'Wrong database')
    result=c.execute(text('UPDATE forest_dossier_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor AND active=:previous'),
        dict(active=active,org=ORG,unit='synthetic-beat',actor='field',previous=not active))
    require(result.rowcount==1,'Unexpected fixture grant state')
"""
    subprocess.run(['docker','compose','-f','compose.lab.yml','exec','-T','api','python','-c',script,'true' if active else 'false'],
                   capture_output=True,text=True,check=True,timeout=30)


def preparedness_browser(page,tokens):
    panel=page.get_by_role('region',name='Synthetic wildfire preparedness planning')
    endpoint=BASE+'/site-design/preparedness'
    button=panel.get_by_role('button',name='Evaluate synthetic preparedness',exact=True)
    budget=panel.get_by_label('Fictional budget (INR)')
    expect(panel).to_be_visible()
    budget.fill('2200000')
    with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith(endpoint)) as pending:
        button.click()
    response=pending.value
    if response.status!=200: raise RuntimeError('Preparedness preview failed')
    body=response.json()
    result=body['result']
    if (body['unit_id']!=UNIT or body['persisted'] is not False or body['independently_verified'] is not False
            or body['engineering_approval'] is not False or body['procurement_authorized_inr']!=0
            or body['physical_activation_authorized'] is not False or result['cost_inr']!=2000000
            or result['scenario_assessment']['worst_case_basis_points']!=8000
            or any(result[k] is not False for k in ('authorises_dispatch','authorises_operations','authorises_procurement','authorises_conservation_claims'))):
        raise RuntimeError('Unexpected preparedness authority or result')
    expect(panel.get_by_role('heading',name='Optimal within fictional model')).to_be_visible()
    expect(panel.get_by_text('Worst-case weighted readiness: 80.00%',exact=True)).to_be_visible()
    expect(panel.get_by_text('Non-persistent preview. Procurement authorized: INR 0. Physical activation and dispatch prohibited.',exact=True)).to_be_visible()
    if len(result['scenario_assessment']['scenarios'])!=3:
        raise RuntimeError('Unexpected fixture scenarios')
    panel.get_by_text('Reproducibility references (not signed or independently verified)',exact=True).click()
    expect(panel.get_by_text('Result: '+body['result_sha256'],exact=True)).to_be_visible()
    budget.fill('1000000')
    expect(panel.get_by_role('heading',name='Optimal within fictional model')).to_have_count(0)
    button.click()
    expect(panel.get_by_role('heading',name='No feasible portfolio within model')).to_be_visible()
    expect(panel.get_by_text('Selected fictional assets:',exact=False)).to_have_count(0)
    headers={'Authorization':'Bearer '+tokens['field']}
    payload={'profile':'central-dry','budget_inr':2200000}
    forged=page.request.post(API+endpoint,headers=headers,data={**payload,'authorises_dispatch':True})
    wrong=page.request.post(API+endpoint.replace('/'+UNIT+'/','/unassigned-beat/'),headers=headers,data=payload)
    if forged.status!=422 or wrong.status!=404:
        raise RuntimeError('Preparedness forged request or jurisdiction accepted')
    # Current grant changes must be enforced even while the panel remains mounted.
    set_preparedness_grant(False)
    try:
        budget.fill('2200000')
        with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith(endpoint)) as pending:
            button.click()
        if pending.value.status!=404: raise RuntimeError('Revoked grant accepted')
        expect(panel.get_by_role('alert')).to_have_text('Request denied or unavailable (HTTP 404)')
        expect(panel.get_by_role('heading',name='Optimal within fictional model')).to_have_count(0)
    finally:
        set_preparedness_grant(True)
    button.click()
    expect(panel.get_by_role('heading',name='Optimal within fictional model')).to_be_visible()
    assert_no_token_storage(page,tokens)
    print('Preparedness native browser: reference, infeasible, forged request, scope, revocation, restored grant passed',flush=True)


def run(page, tokens):
    step = 'initial navigation'
    browser_errors = []
    page.on('pageerror', lambda error: browser_errors.append(type(error).__name__))
    navigation_status = None
    try:
        navigation = page.goto(WEB,wait_until='domcontentloaded')
        navigation_status = navigation.status if navigation is not None else None
        expect(page.get_by_role('heading',name='Forest Operations Centre')).to_be_visible()
        step = 'wrong jurisdiction denied'
        page.get_by_label('Unit identifier').fill('unassigned-beat')
        page.get_by_label('Lab access token').fill(tokens['field'])
        with page.expect_response(lambda response:
            response.request.method == 'GET' and
            response.url.endswith('/api/v1/forest/units/unassigned-beat/context')
        ) as denied_context:
            page.get_by_role('button',name='Connect',exact=True).click()
        assert denied_context.value.status == 404, 'Wrong-jurisdiction context must be denied with HTTP 404'
        expect(page.get_by_text('Request denied or unavailable',exact=False)).to_be_visible()
        expect(page.get_by_role('heading',name='Synthetic beat',exact=True)).to_have_count(0)
        step = 'field workspace connection'
        connected(page,tokens['field'],'field')
        step = 'field readiness overview'
        readiness=page.locator('[data-readiness-workspace]')
        expect(readiness.locator('[data-readiness-hold]')).to_have_text('Physical and statutory readiness: HOLD — not verified.')
        summary=readiness.locator('[data-readiness-set="asu-01"]')
        expect(summary.get_by_text('Equipment registry: 3 visible credentials.',exact=True)).to_be_visible()
        expect(summary.get_by_text('Gateway registry: No visible gateway set; unknown.',exact=True)).to_be_visible()
        expect(summary.get_by_text('Spatial evidence: No visible position; unknown.',exact=True)).to_be_visible()
        expect(summary.get_by_text('Live connectivity, battery, local pending evidence, physical maintenance condition and installed inventory: unknown.',exact=True)).to_be_visible()
        step = 'field action visibility'
        expect(page.get_by_role('button',name='Register inactive device')).to_have_count(0)
        expect(page.get_by_role('button',name='Review synthetic approval')).to_have_count(0)
        step = 'field measurement selection'
        panel=page.get_by_role('region',name='Scoped equipment and measurements')
        step = 'field measurement device button'
        expect(device(page,'weather-01').get_by_role('button',name='View measurements',exact=True)).to_be_enabled()
        device(page,'weather-01').get_by_role('button',name='View measurements',exact=True).click()
        step = 'field measurement run input'
        expect(panel.get_by_role('heading',name='Historical measurements — lab-weather-01')).to_be_visible()
        panel.get_by_label('Telemetry run identifier',exact=True).fill('acceptance')
        step = 'field measurement load button'
        panel.get_by_role('button',name='Load verified page',exact=True).click()
        step = 'field measurement evidence rendering'
        expect(page.get_by_text('air temperature',exact=True)).to_be_visible()
        expect(page.get_by_text('SYNTHETIC-WX-1',exact=False).first).to_be_visible()
        expect(page.get_by_text('1 numeric frames in',exact=False)).to_be_visible()
        assert_no_token_storage(page,tokens)
        step = 'manual observation form availability'
        form=page.locator('[data-manual-observation-form]')
        expect(form).to_be_visible()
        expect(form.locator('#manual-observation-ref')).to_be_enabled()
        step = 'manual observation reference'
        form.locator('#manual-observation-ref').fill('browser-manual-acceptance')
        step = 'manual observation signal'
        form.locator('#manual-observation-kind').select_option('SMOKE')
        step = 'manual observation timestamp'
        form.locator('#manual-observation-time').fill('2026-12-04T17:00:00+05:30')
        step = 'manual observation note'
        form.locator('#manual-observation-note').fill('Native browser manual synthetic smoke')
        step = 'manual observation form validity'
        invalid=form.evaluate("el => [...el.elements].filter(e=>e.validity&&!e.validity.valid).map(e=>e.id)")
        if invalid: raise RuntimeError('Invalid manual observation controls')
        step = 'manual observation HTTP submission'
        with page.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/wildfire/units/'+UNIT+'/observations')) as pending:
            form.get_by_role('button',name='Record synthetic observation',exact=True).click()
        result=pending.value
        if result.status!=201: raise RuntimeError('Manual submission failed')
        observation=result.json()
        observation_id=observation.get('id')
        if not observation_id or observation.get('status')!='OBSERVATION_ONLY' or observation.get('simulated') is not True:
            raise RuntimeError('Unexpected manual receipt')
        step = 'manual observation refreshed receipt'
        expect(page.get_by_text('SMOKE — browser-manual-acceptance',exact=True)).to_be_visible()
        expect(page.get_by_text('Synthetic observation receipt recorded; not a confirmed fire or operational incident.',exact=True)).to_be_visible()
        step = 'field dossier submission'
        page.locator('#dossier-request').fill('browser-acceptance')
        page.locator('#dossier-site').fill('VIRTUAL-BROWSER')
        page.locator('#dossier-purpose').fill('Native browser acceptance only')
        page.locator('#dossier-count').fill('1')
        step = 'dossier form validity'
        invalid = page.locator('#dossier-request').evaluate("el => [...el.form.elements].filter(e => e.validity && !e.validity.valid).map(e => e.id)")
        if invalid: raise RuntimeError('Invalid dossier controls')
        step = 'dossier submission request'
        page.get_by_role('button',name='Create virtual dossier').click()
        expect(page.get_by_text('Virtual dossier saved',exact=True)).to_be_visible()
        step = 'dossier review request target'
        browser_dossier=page.get_by_text('VIRTUAL-BROWSER · 1 sets · Native browser acceptance only',exact=True).locator('..')
        dossier_id=browser_dossier.get_attribute('data-dossier-id')
        if not dossier_id: raise RuntimeError('Dossier identity missing')
        browser_dossier=page.locator('[data-dossier-id="'+dossier_id+'"]')
        step = 'dossier review HTTP receipt'
        with page.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/dossiers/'+dossier_id+'/request-review')) as pending:
            browser_dossier.get_by_role('button',name='Request review',exact=True).click()
        response=pending.value
        if response.status!=200: raise RuntimeError('Unexpected review response status')
        receipt=response.json()
        if receipt.get('id')!=dossier_id or receipt.get('review_requested') is not True or receipt.get('physical_activation_authorized') is not False:
            raise RuntimeError('Unexpected review receipt state')
        step = 'dossier review authoritative refreshed state'
        response=page.request.get(API+BASE+'/dossiers',headers={'Authorization':'Bearer '+tokens['field']})
        if response.status!=200: raise RuntimeError('Dossier refresh denied')
        items=[item for item in response.json()['items'] if item['id']==dossier_id]
        if len(items)!=1 or items[0].get('review_requested') is not True:
            raise RuntimeError('Review state not persisted')
        step = 'dossier review refreshed notice'
        expect(page.get_by_text('Review requested; dossier remains draft',exact=True)).to_be_visible()
        step = 'dossier review refreshed state visible'
        expect(browser_dossier.locator('[data-review-state="requested"]')).to_have_text('Review requested — dossier remains draft.')
        expect(browser_dossier.locator('[data-review-state="requested"]')).to_be_visible()
        step = 'dossier review repeated action unavailable'
        # Inspect the exact card's DOM atomically after the visible state is confirmed.
        # Only fixed labels/counts are logged; no credentials or dossier content.
        counts=browser_dossier.evaluate("""el => ({
          requested: el.querySelectorAll('[data-review-state="requested"]').length,
          requestButtons: [...el.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Request review').length,
          completedButtons: [...el.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Review requested').length
        })""")
        print('Review control counts: '+json.dumps(counts),flush=True)
        if counts!={'requested':1,'requestButtons':0,'completedButtons':0}:
            raise RuntimeError('Unexpected repeated review control')
        step = 'dossier review disconnect enabled'
        expect(page.get_by_role('button',name='Disconnect',exact=True)).to_be_enabled()
        step = 'dossier review disconnect cleanup'
        disconnected(page)
        step = 'field cannot review'
        connected(page,tokens['field'],'review')
        expect(page.get_by_text('Dossier workspace unavailable or not granted.',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Ready for assessment')).to_have_count(0)
        expect(page.get_by_role('button',name='Support synthetic signal')).to_have_count(0)
        disconnected(page)
        step = 'independent supervisory review and spatial scope'
        connected(page,tokens['reviewer'],'review')
        expect(page.get_by_text('Synthetic ASU-01 (asu-01) — x: 25, y: 60',exact=True)).to_be_visible()
        step = 'scoped specialist guidance'
        specialist=page.locator('[data-specialist-workspace]')
        specialist.get_by_label('Assessment set').select_option('asu-01')
        specialist.get_by_label('Assessment run identifier').fill('acceptance')
        specialist.get_by_role('button',name='Load specialist guidance').click()
        expect(specialist.get_by_text('Measurement quality review required',exact=True)).to_be_visible()
        expect(specialist.get_by_text('Scientific method not approved',exact=True)).to_be_visible()
        expect(specialist.get_by_text('Physical and statutory authority: HOLD — not verified.',exact=True)).to_be_visible()
        step = 'scoped task history'
        specialist.get_by_role('button',name='Load my task history').click()
        expect(specialist.get_by_text('State: COMPLETED',exact=True)).to_be_visible()
        expect(specialist.locator('[data-task-history]').get_by_text('COMPLETED · attempt 1',exact=False)).to_be_visible()
        specialist.get_by_label('Assessment run identifier').fill('absent')
        expect(specialist.locator('[data-specialist-guidance]')).to_have_count(0)
        specialist.get_by_role('button',name='Load specialist guidance').click()
        expect(specialist.get_by_text('Numeric evidence unavailable',exact=True)).to_be_visible()
        page.get_by_label('Reason for next review decision').fill('Independent synthetic browser review')
        page.get_by_role('button',name='Ready for assessment',exact=True).click()
        expect(page.get_by_text('Synthetic review recorded',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Ready for assessment',exact=True)).to_have_count(0)
        expect(page.get_by_role('button',name='Disconnect',exact=True)).to_be_enabled()
        disconnected(page)
        step = 'reviewed manual observation reviewer connection'
        connected(page,tokens['reviewer'],'review')
        step = 'reviewed manual observation source selection'
        target=page.get_by_text('Native browser manual synthetic smoke',exact=True).locator('..')
        page.get_by_label('Reason for next review decision').fill('Native browser independent manual review')
        with page.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/observations/'+observation_id+'/review')) as pending:
            target.get_by_role('button',name='Support synthetic signal',exact=True).click()
        result=pending.value
        if result.status!=201 or result.json().get('operational_incident') is not False:
            raise RuntimeError('Manual review failed')
        step = 'reviewed manual observation refreshed handoff'
        handoff=page.locator('[data-reviewed-candidates] [data-reviewed-observation="'+observation_id+'"]')
        expect(handoff.get_by_text('SMOKE — reviewed synthetic candidate',exact=True)).to_be_visible()
        expect(handoff.get_by_text('Native browser independent manual review',exact=True)).to_be_visible()
        expect(page.get_by_text('Observation review recorded; no operational incident',exact=True)).to_be_visible()
        disconnected(page)
        step = 'interactive wildfire lifecycle'
        # Reuse the browser's independently reviewed observation; the native
        # fixture has already installed separate scoped grants and identities.
        stages=[
            ('incident-opener','OPEN_INCIDENT','Open synthetic incident','open-synthetic-incident'),
            ('reviewer','ASSIGN_RESPONSE','Assign synthetic response','assign-synthetic-response'),
            ('field','RECORD_EXECUTION','Record synthetic execution','record-synthetic-execution'),
            ('incident-closer','CLOSE_INCIDENT','Independent closure','close-synthetic-incident'),
            ('recovery-science','ASSESS_RECOVERY','Specialist recovery assessment','assess-synthetic-recovery'),
        ]
        for actor,action,label,suffix in stages:
            step='lifecycle connect '+action
            connected(page,tokens[actor],'lifecycle')
            row=page.locator('[data-lifecycle-observation="'+observation_id+'"]')
            form=row.locator('[data-lifecycle-action="'+action+'"]')
            expect(form).to_be_visible()
            step='lifecycle form '+action
            if action=='ASSIGN_RESPONSE':
                form.get_by_label('Assigned field officer identifier').fill('field')
            form.locator('textarea').fill('Synthetic browser qualification '+action)
            expect(form.get_by_role('button',name=label,exact=True)).to_be_enabled()
            step='lifecycle receipt '+action
            with page.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/'+observation_id+'/'+suffix)) as pending:
                form.get_by_role('button',name=label,exact=True).click()
            result=pending.value
            receipt=result.json()
            if result.status!=201 or receipt.get('observation_id')!=observation_id or receipt.get('simulated') is not True or receipt.get('response_authorized') is not False:
                raise RuntimeError('Invalid lifecycle receipt')
            expect(page.get_by_text('Synthetic action recorded. No operational authority granted.',exact=True)).to_be_visible()
            expect(form).to_have_count(0)
            assert_no_token_storage(page,tokens)
            disconnected(page)
        step='lifecycle completed readback'
        connected(page,tokens['recovery-science'],'lifecycle')
        row=page.locator('[data-lifecycle-observation="'+observation_id+'"]')
        expect(row.get_by_text('SMOKE — Recovery assessment declared',exact=True)).to_be_visible()
        expect(row.locator('[data-lifecycle-action]')).to_have_count(0)
        disconnected(page)
        step='lifecycle ungranted IT'
        connected(page,tokens['it'],'lifecycle')
        expect(page.get_by_text('Lifecycle unavailable. No zero-count assumption.',exact=True)).to_be_visible()
        expect(page.locator('[data-lifecycle-action]')).to_have_count(0)
        disconnected(page)
        step = 'IT revocation'
        connected(page,tokens['it'],'equipment')
        expect(page.locator('[data-readiness-dossiers]').get_by_text('Not requested in equipment mode.',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='View measurements')).to_have_count(0)
        expect(page.get_by_role('button',name='Review synthetic approval')).to_have_count(0)
        device(page,'weather-01').get_by_role('button',name='Review revocation').click()
        expect(page.get_by_role('heading',name='Confirm terminal revocation')).to_be_visible()
        page.get_by_role('button',name='Confirm revocation',exact=True).click()
        expect(page.get_by_text('Synthetic device decision recorded',exact=True)).to_be_visible()
        expect(device(page,'weather-01').get_by_text('Credential: REVOKED',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Disconnect',exact=True)).to_be_enabled()
        disconnected(page)
        step = 'historical measurement after credential revocation'
        connected(page,tokens['field'],'field')
        panel=page.get_by_role('region',name='Scoped equipment and measurements')
        step = 'field measurement device button'
        expect(device(page,'weather-01').get_by_role('button',name='View measurements',exact=True)).to_be_enabled()
        device(page,'weather-01').get_by_role('button',name='View measurements',exact=True).click()
        step = 'field measurement run input'
        expect(panel.get_by_role('heading',name='Historical measurements — lab-weather-01')).to_be_visible()
        panel.get_by_label('Telemetry run identifier',exact=True).fill('acceptance')
        step = 'field measurement load button'
        panel.get_by_role('button',name='Load verified page',exact=True).click()
        expect(page.get_by_text('Credential: inactive.',exact=False)).to_be_visible()
        expect(page.get_by_text('air temperature',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        step = 'preparedness native browser acceptance'
        preparedness_browser(page,tokens)
        step = 'ecological research native browser acceptance'
        ecology=page.get_by_role('region',name='Synthetic ecological research')
        fixture=ecology.get_by_label('Fictional ecological fixture')
        evaluate=ecology.get_by_role('button',name='Evaluate ecological fixture')
        expect(ecology).to_be_visible()
        evaluate.click()
        expect(ecology.get_by_text('Illustrative soil stock: 42.12 tC/ha',exact=True)).to_be_visible()
        fixture.select_option('flux-complete')
        expect(ecology.get_by_text('Illustrative soil stock:',exact=False)).to_have_count(0)
        evaluate.click()
        expect(ecology.get_by_text('Interval coverage: 100%',exact=True)).to_be_visible()
        expect(ecology.get_by_text('Period integral: 0.086479 gC/m²',exact=True)).to_be_visible()
        fixture.select_option('flux-incomplete')
        evaluate.click()
        expect(ecology.get_by_text('Interval coverage: 50%',exact=True)).to_be_visible()
        expect(ecology.get_by_text('Period integral: Unavailable — incomplete coverage',exact=True)).to_be_visible()
        expect(ecology.get_by_text('Non-persistent preview. Credit eligibility, issuance and external transfer not authorized.',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        step = 'engineering planning draft and export'
        panel=page.get_by_role('region',name='ASU engineering planning')
        panel.get_by_label('Virtual design reference').fill('VIRTUAL-BROWSER-DESIGN')
        panel.get_by_text('Equipment quantities, reuse, energy and costs — 14 functions',exact=True).click()
        equipment=panel.get_by_text('EQ01 — Visible / thermal imaging',exact=True).locator('..')
        equipment.get_by_label('Required count').fill('1')
        equipment.get_by_label('Reusable count').fill('0')
        panel.get_by_role('button',name='Calculate indicative design').click()
        expect(panel.get_by_role('heading',name='Indicative design — not approved')).to_be_visible()
        step = 'OEM declaration entry'
        panel.get_by_text('OEM qualification declarations — optional, unverified',exact=True).click()
        panel.get_by_role('button',name='Add OEM candidate',exact=True).click()
        candidate=panel.locator('[data-oem-candidate="0"]')
        candidate.get_by_role('button',name='Use documented offline profile',exact=True).click()
        expect(candidate.get_by_label('Manufacturer',exact=True)).to_have_value('Axis')
        expect(candidate.get_by_label('Exact model',exact=True)).to_have_value('AXIS Q1952-E')
        candidate.get_by_label('Exact SKU',exact=True).fill('FIXTURE-01')
        candidate.get_by_label('Firmware version',exact=True).fill('fixture-v1')
        expect(candidate.get_by_label('Interface profile reference')).to_have_value('AXIS-Q1952-E-ONVIF-MEDIA1-FIXTURE/1')
        candidate.get_by_role('button',name='Add evidence reference').click()
        ev=candidate.locator('[data-oem-evidence="0"]')
        ev.get_by_label('Document reference').fill('fixture://manual')
        ev.get_by_label('Document revision').fill('1')
        ev.get_by_label('Source date').fill('2026-12-03')
        ev.get_by_label('Declared document SHA-256').fill('a'*64)
        step = 'offline diagnostics opt-in and edit reset'
        selector=panel.get_by_label('Run offline fixture for candidate 1 (EQ01)',exact=True)
        selector.check()
        candidate.get_by_label('Firmware version',exact=True).fill('fixture-v2')
        expect(selector).not_to_be_checked()
        candidate.get_by_label('Firmware version',exact=True).fill('fixture-v1')
        selector.check()
        step = 'candidate lifecycle planning'
        panel.get_by_text('Asset lifecycle planning — optional, unverified',exact=True).click()
        panel.get_by_label('Lifecycle planning date').fill('2026-12-03')
        lifecycle=panel.locator('[data-lifecycle-candidate="0"]')
        lifecycle.locator('summary').click()
        lifecycle.get_by_label('Inspection target date').fill('2026-12-04')
        lifecycle.get_by_label('Inspection responsible role or team').fill('Field inspection team')
        lifecycle.get_by_label('Inspection declared evidence reference').select_option('0')
        step = 'equipment commissioning declaration'
        panel.get_by_text('Equipment commissioning declarations — optional, unverified',exact=True).click()
        panel.get_by_role('button',name='Add equipment instance',exact=True).click()
        asset=panel.locator('[data-commissioning-asset="0"]')
        asset.get_by_label('Declared serial number',exact=True).fill('FIXTURE-SERIAL-BROWSER')
        asset.get_by_label('Declared asset tag',exact=True).fill('FIXTURE-TAG-BROWSER')
        asset.get_by_label('Declared instance firmware',exact=True).fill('fixture-v1')
        asset.get_by_label('Commissioning declaration date',exact=True).fill('2026-12-03')
        check=asset.locator('[data-commissioning-check="ASSET_IDENTITY"]')
        check.get_by_label('ASSET IDENTITY declaration').select_option('DECLARED_PASS')
        check.get_by_label('Instance evidence reference',exact=True).fill('fixture://asset-record')
        check.get_by_label('Instance evidence revision',exact=True).fill('1')
        check.get_by_label('Instance evidence date',exact=True).fill('2026-12-03')
        check.get_by_label('Declared instance evidence SHA-256',exact=True).fill('b'*64)
        panel.get_by_label('Unique dossier request reference').fill('browser-engineering')
        panel.get_by_label('Explicit virtual set count').fill('0')
        panel.get_by_role('button',name='Save design as draft dossier').click()
        expect(page.get_by_text('Engineering draft saved; no procurement approval',exact=True)).to_be_visible()
        design_dossier=page.get_by_text('VIRTUAL-BROWSER-DESIGN · 0 sets · Synthetic engineering planning',exact=True).locator('..')
        step = 'OEM declaration persisted and exported'
        expect(design_dossier.locator('[data-oem-summary]')).to_have_text('1 OEM candidate declaration(s) — HOLD_UNVERIFIED')
        expect(design_dossier.locator('[data-oem-diagnostics]')).to_have_text('1 offline fixture(s) — 0 physical units tested')
        expect(design_dossier.locator('[data-lifecycle-summary]')).to_have_text('1 candidate cohort(s) — lifecycle planning only; 0 physical assets verified')
        expect(design_dossier.locator('[data-commissioning-summary]')).to_have_text('1 declared equipment instance(s) — 0 physical assets verified; HOLD')
        with page.expect_download() as download:
            design_dossier.get_by_role('button',name='Export verified design JSON').click()
        packet=json.loads(download.value.path().read_text())
        if packet['procurement_authorized_inr']!=0 or packet['engineering']['result']['daily_load_wh'] is not None:
            raise RuntimeError('Unknown planning inputs or authorization changed')
        qualification=packet['qualification']
        if (qualification['qualification_status']!='HOLD_UNVERIFIED' or qualification['document_bytes_verified'] is not False
                or qualification['coverage'][0]['declared_new']!=1 or qualification['coverage'][0]['unallocated']!=0
                or qualification['declaration']['candidates'][0]['firmware']!='fixture-v1'):
            raise RuntimeError('Unexpected OEM declaration state')
        diagnostics=packet['diagnostics']
        if (diagnostics['selected_candidate_indices']!=[0] or diagnostics['physical_units_tested']!=0
                or diagnostics['actual_candidate_capture'] is not False
                or diagnostics['qualification_sha256']!=qualification['declaration_sha256']
                or diagnostics['manifest']['results'][0]['diagnostic_status']!='FIXTURE_DECODED'):
            raise RuntimeError('Unexpected offline diagnostic evidence')
        commissioning=packet['commissioning']
        instance=commissioning['assets'][0]
        if (commissioning['qualification_sha256']!=qualification['declaration_sha256']
                or commissioning['physical_assets_verified']!=0 or commissioning['physical_activation_authorized'] is not False
                or instance['serial_number']!='FIXTURE-SERIAL-BROWSER' or instance['firmware_comparison']!='DECLARED_MATCH'
                or instance['physical_identity_verified'] is not False or instance['installation_accepted'] is not False
                or instance['checks'][0]['disposition']!='DECLARED_PASS' or instance['checks'][0]['document_bytes_verified'] is not False):
            raise RuntimeError('Unexpected commissioning declaration')
        lifecycle=packet['lifecycle']
        inspection=next(x for x in lifecycle['candidate_plans'][0]['tasks'] if x['kind']=='INSPECTION')
        if (lifecycle['qualification_sha256']!=qualification['declaration_sha256'] or lifecycle['physical_assets_verified']!=0
                or lifecycle['maintenance_completion_verified'] is not False or inspection['days_from_planning_date']!=1
                or inspection['completion_verified'] is not False or inspection['evidence_index']!=0):
            raise RuntimeError('Unexpected lifecycle planning evidence')
        with page.expect_download() as download:
            design_dossier.get_by_role('button',name='Export indicative BOQ CSV').click()
        if 'PLANNING_ONLY_NO_PROCUREMENT_AUTHORIZATION' not in download.value.path().read_text():
            raise RuntimeError('BOQ warning missing')
        step = 'lifecycle planning CSV'
        import csv
        with page.expect_download() as download:
            design_dossier.get_by_role('button',name='Export lifecycle planning CSV').click()
        records=list(csv.reader(download.value.path().read_text().splitlines()))
        if records[0]!=['status','PLANNING_ONLY_NO_PHYSICAL_OR_PROCUREMENT_AUTHORIZATION'] or records[1]!=['dossier_sha256',packet['dossier_sha256']] or records[2]!=['lifecycle_sha256',lifecycle['lifecycle_sha256']]:
            raise RuntimeError('Lifecycle CSV binding mismatch')
        tasks={row[4]:row for row in records[6:]}
        if len(tasks)!=6 or tasks['INSPECTION'][5:8]!=['2026-12-04','1','FUTURE_TARGET'] or tasks['CALIBRATION'][5:8]!=['UNKNOWN','UNKNOWN','UNSCHEDULED'] or any(row[-1]!='FALSE' for row in tasks.values()):
            raise RuntimeError('Lifecycle CSV planning status mismatch')
        if any('Field inspection team' in field or 'fixture://manual' in field for row in records for field in row):
            raise RuntimeError('Unbounded free text in lifecycle CSV')
        step = 'session observation queue lost network retry'
        form=page.locator('[data-manual-observation-form]')
        queue=page.get_by_role('region',name='Session-only observation queue')
        form.locator('#manual-observation-ref').fill('browser-session-draft')
        form.locator('#manual-observation-kind').select_option('OTHER')
        form.locator('#manual-observation-time').fill('2026-12-04T17:00:00+05:30')
        form.locator('#manual-observation-note').fill('Synthetic retry fixture')
        form.get_by_role('button',name='Hold synthetic draft in session').click()
        expect(queue.get_by_text('1 of 20 draft slots used.',exact=True)).to_be_visible()
        expect(queue.get_by_text('OTHER — browser-session-draft',exact=True)).to_be_visible()
        step = 'encrypted draft backup export'
        backup_passphrase='synthetic-backup-fixture-passphrase'
        queue.get_by_label('Backup passphrase').fill(backup_passphrase)
        with page.expect_download() as backup:
            queue.get_by_role('button',name='Save encrypted drafts').click()
        encrypted_bytes=backup.value.path().read_bytes()
        envelope=json.loads(encrypted_bytes)
        if set(envelope)!={'format','salt','iv','ciphertext'} or envelope['format']!='ARANYA-SYNTHETIC-DRAFT-BACKUP/1':
            raise RuntimeError('Unexpected encrypted envelope')
        if any(v.encode() in encrypted_bytes for v in [backup_passphrase,'browser-session-draft','Synthetic retry fixture',*tokens.values()]):
            raise RuntimeError('Sensitive plaintext in encrypted backup')
        expect(queue.get_by_label('Backup passphrase')).to_have_value('')
        step = 'session observation queue lost network retry'
        route_pattern='**/api/v1/wildfire/units/'+UNIT+'/observations'
        def fail_observation(route):
            if route.request.method=='POST':
                route.abort()
            else:
                route.continue_()
        page.route(route_pattern,fail_observation)
        try:
            queue.get_by_role('button',name='Retry exact draft').click()
            expect(page.get_by_role('button',name='↻ Refresh',exact=True)).to_be_enabled()
            expect(queue.get_by_text('1 of 20 draft slots used.',exact=True)).to_be_visible()
        finally:
            page.unroute(route_pattern,fail_observation)
        with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/wildfire/units/'+UNIT+'/observations')) as pending:
            queue.get_by_role('button',name='Retry exact draft').click()
        retry=pending.value
        if retry.status!=201 or retry.json().get('client_event_id')!='browser-session-draft':
            raise RuntimeError('Session draft receipt mismatch')
        expect(queue.get_by_text('0 of 20 draft slots used.',exact=True)).to_be_visible()
        expect(page.get_by_text('OTHER — browser-session-draft',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        step = 'reload clears authorization'
        page.reload(wait_until='networkidle')
        expect(page.get_by_label('Lab access token')).to_have_value('')
        expect(page.get_by_role('heading',name='Synthetic beat',exact=True)).to_have_count(0)
        expect(page.get_by_role('region',name='Synthetic wildfire preparedness planning')).to_have_count(0)
        expect(page.get_by_role('region',name='Synthetic ecological research')).to_have_count(0)
        expect(page.get_by_role('region',name='Session-only observation queue')).to_have_count(0)
        assert_no_token_storage(page,tokens)
        step = 'encrypted draft reauthorization and rejection'
        connected(page,tokens['field'],'field')
        queue=page.get_by_role('region',name='Session-only observation queue')
        expect(queue.get_by_text('0 of 20 draft slots used.',exact=True)).to_be_visible()
        def restore_backup(data,password):
            queue.get_by_label('Backup passphrase').fill(password)
            queue.get_by_label('Encrypted draft file').set_input_files(dict(name='synthetic-backup.json',mimeType='application/json',buffer=data))
            queue.get_by_role('button',name='Restore encrypted drafts').click()
            expect(queue.get_by_label('Backup passphrase')).to_have_value('')
        restore_backup(encrypted_bytes,'incorrect-fixture-passphrase')
        expect(page.get_by_text('Backup cannot be opened for this authorized scope; check file and passphrase',exact=True)).to_be_visible()
        expect(queue.get_by_text('0 of 20 draft slots used.',exact=True)).to_be_visible()
        import base64
        corrupted=bytearray(base64.b64decode(envelope['ciphertext']))
        corrupted[0]^=1
        modified={**envelope,'ciphertext':base64.b64encode(corrupted).decode('ascii')}
        restore_backup(json.dumps(modified).encode(),backup_passphrase)
        expect(page.get_by_text('Backup cannot be opened for this authorized scope; check file and passphrase',exact=True)).to_be_visible()
        expect(queue.get_by_text('0 of 20 draft slots used.',exact=True)).to_be_visible()
        step = 'encrypted draft restore and idempotent replay'
        restore_backup(encrypted_bytes,backup_passphrase)
        expect(queue.get_by_text('1 of 20 draft slots used.',exact=True)).to_be_visible()
        restore_backup(encrypted_bytes,backup_passphrase)
        expect(queue.get_by_text('1 of 20 draft slots used.',exact=True)).to_be_visible()
        with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/wildfire/units/'+UNIT+'/observations')) as pending:
            queue.get_by_role('button',name='Retry exact draft').click()
        replay=pending.value
        if replay.status!=200 or replay.json()!=retry.json():
            raise RuntimeError('Restored draft did not replay exact authoritative receipt')
        expect(queue.get_by_text('0 of 20 draft slots used.',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        disconnected(page)
    except Exception as exc:
        # Emit only non-sensitive navigation metadata; never browser exception text,
        # request headers, tokens, cookies, storage values or page body contents.
        if step in ('initial navigation', 'wrong jurisdiction denied', 'field workspace connection', 'field measurement device button', 'session observation queue lost network retry'):
            try:
                def safe_probe(probe, fallback):
                    try:
                        return probe()
                    except Exception as probe_error:
                        return fallback
                diagnostic = {
                    'url': safe_probe(lambda: page.url, ''),
                    'title': safe_probe(lambda: page.title(), ''),
                    'ready_state': safe_probe(lambda: page.evaluate('document.readyState'), 'unavailable'),
                    'headings': safe_probe(lambda: page.locator('h1,h2').all_text_contents()[:12], []),
                    'navigation_status': navigation_status,
                    'page_error_types': browser_errors[:8],
                    'paragraphs': page.locator('p').all_text_contents()[:8],
                    'capability_probe': page.evaluate("""async () => {
                      try {
                        const response = await fetch('http://127.0.0.1:8000/api/v1/platform/capabilities', {cache:'no-store'});
                        const value = await response.json();
                        return {
                          status: response.status,
                          contract: value?.contract,
                          environment: value?.runtime?.environment,
                          application_domain: value?.runtime?.application_domain,
                          feature_count: Object.keys(value?.features || {}).length,
                          forest_context_available: value?.features?.forest_context?.available,
                          forest_context_mode: value?.features?.forest_context?.mode
                        };
                      } catch (error) {
                        return {error_type: error?.name || 'unknown'};
                      }
                    }"""),
                    'navigation_error_type': type(exc).__name__,
                    'login_form_visible': page.locator('[data-session-login="true"]').count() > 0,
                    'context_heading_count': page.get_by_role('heading',name='Synthetic beat',exact=True).count(),
                    'weather_device_count': page.locator('[data-equipment-key="lab-weather-01"]').count(),
                    'weather_device_text': page.locator('[data-equipment-key="lab-weather-01"]').all_text_contents()[:2],
                    'weather_measurement_button_count': page.locator('[data-equipment-key="lab-weather-01"]').get_by_role('button',name='View measurements',exact=True).count(),
                    'weather_measurement_button_disabled': page.locator('[data-equipment-key="lab-weather-01"]').get_by_role('button',name='View measurements',exact=True).is_disabled() if page.locator('[data-equipment-key="lab-weather-01"]').get_by_role('button',name='View measurements',exact=True).count() else None,
                    'session_queue_text': page.get_by_role('region',name='Session-only observation queue').all_text_contents()[:2],
                    'refresh_button_count': page.get_by_role('button',name='↻ Refresh',exact=True).count(),
                    'refresh_button_disabled': page.get_by_role('button',name='↻ Refresh',exact=True).is_disabled() if page.get_by_role('button',name='↻ Refresh',exact=True).count() else None,
                    'retry_button_count': page.get_by_role('button',name='Retry exact draft',exact=True).count(),
                    'retry_button_disabled': page.get_by_role('button',name='Retry exact draft',exact=True).is_disabled() if page.get_by_role('button',name='Retry exact draft',exact=True).count() else None,
                    'visible_error_paragraphs': page.locator('main .messages p').all_text_contents()[:5],
                    'main_heading_text': page.locator('main h1,main h2').all_text_contents()[:12],
                    'capability_contract': page.evaluate("""async () => {
                      try {
                        const response = await fetch('http://127.0.0.1:8000/api/v1/platform/capabilities', {
                          method: 'GET', cache: 'no-store', credentials: 'omit'
                        });
                        const value = await response.json();
                        const features = value && value.features;
                        const featureValues = features && typeof features === 'object' ? Object.values(features) : [];
                        const openapiResponse = await fetch('http://127.0.0.1:8000/openapi.json', {
                          method: 'GET', cache: 'no-store', credentials: 'omit'
                        });
                        const openapi = openapiResponse.ok ? await openapiResponse.json() : null;
                        const registeredContextPaths = openapi?.paths && typeof openapi.paths === 'object'
                          ? Object.keys(openapi.paths).filter(path => path.endsWith('/context')).sort()
                          : [];
                        const invalid = [];
                        if (value?.contract !== 'ARANYA-CAPABILITIES/1') invalid.push('contract');
                        if (!['development','test','staging','production'].includes(value?.runtime?.environment)) invalid.push('runtime.environment');
                        if (!['forest','economy','combined_lab'].includes(value?.runtime?.application_domain)) invalid.push('runtime.application_domain');
                        if (typeof value?.runtime?.simulation !== 'boolean') invalid.push('runtime.simulation');
                        if (value?.runtime?.release_state !== 'HOLD') invalid.push('runtime.release_state');
                        if (typeof value?.domains?.forest !== 'boolean' || typeof value?.domains?.economy !== 'boolean') invalid.push('domains');
                        if (typeof value?.authorization_notice !== 'string' || !value.authorization_notice) invalid.push('authorization_notice');
                        if (!features || featureValues.length !== 8) invalid.push('features.count');
                        if (featureValues.some(feature => !feature || typeof feature.available !== 'boolean' ||
                            !['managed','simulation','advisory','unavailable'].includes(feature.mode) ||
                            typeof feature.reason !== 'string' || !feature.reason)) invalid.push('features.shape');
                        return {
                          http_status: response.status,
                          contract: value?.contract ?? null,
                          runtime_environment: value?.runtime?.environment ?? null,
                          application_domain: value?.runtime?.application_domain ?? null,
                          simulation_type: typeof value?.runtime?.simulation,
                          release_state: value?.runtime?.release_state ?? null,
                          domain_keys: value?.domains ? Object.keys(value.domains).sort() : [],
                          domain_forest_enabled: value?.domains?.forest ?? null,
                          openapi_status: openapiResponse.status,
                          registered_context_paths: registeredContextPaths,
                          feature_keys: features ? Object.keys(features).sort() : [],
                          feature_count: featureValues.length,
                          forest_context: features?.forest_context ? {
                            available: features.forest_context.available,
                            mode: features.forest_context.mode,
                            reason: features.forest_context.reason,
                          } : null,
                          forest_observations: features?.forest_observations ? {
                            available: features.forest_observations.available,
                            mode: features.forest_observations.mode,
                            reason: features.forest_observations.reason,
                          } : null,
                          invalid,
                        };
                      } catch (error) {
                        return { fetch_error_type: error?.name ?? 'Error' };
                      }
                    }"""),
                }
                print('FOREST_BROWSER_NAVIGATION_DIAGNOSTIC '+json.dumps(diagnostic,sort_keys=True),flush=True)
            except Exception as diagnostic_error:
                print('FOREST_BROWSER_NAVIGATION_DIAGNOSTIC '+json.dumps({
                    'navigation_error_type':type(exc).__name__,
                    'diagnostic_error_type':type(diagnostic_error).__name__,
                },sort_keys=True),flush=True)
        raise RuntimeError('Browser acceptance failed at: '+step) from None


if __name__ == '__main__':
    tokens=lab_tokens()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            context=browser.new_context(viewport={'width':390,'height':844})
            page=context.new_page()
            page.set_default_timeout(15000)
            expect.set_options(timeout=15000)
            run(page,tokens)
            # Emit a closed, versioned receipt only after every assertion and cleanup passes.
            print('FOREST_CONSOLIDATION_ACCEPTANCE '+json.dumps({"contract":"ARANYA-FOREST-CONSOLIDATION-BROWSER/1","preparedness_reference_and_revocation":True,"ecology_complete_and_incomplete":True,"session_draft_network_retry":True,"encrypted_backup_reload_and_restore":True,"wrong_passphrase_rejected":True,"tampered_ciphertext_rejected":True,"acknowledged_draft_idempotent_replay":True,"session_cleanup":True,"synthetic":True,"production_authorized":False,"network_fault_injection":True,"offline_login_qualified":False},sort_keys=True),flush=True)
            print('Native Chromium acceptance: field, review, IT, scope denial, historical evidence, session cleanup passed')
        finally:
            browser.close()
