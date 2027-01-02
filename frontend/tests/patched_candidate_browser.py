"""Targeted candidate browser checks using the existing synthetic lab fixture.
No token values, screenshots, raw browser exceptions, or production data.
"""
import json
import subprocess
from playwright.sync_api import sync_playwright, expect
from forest_browser import WEB, connected, disconnected, device, assert_no_token_storage

def tokens_for_fixture():
    script = """
import json
from sqlalchemy import text
from app.db import engine,RUNTIME
from app.auth import Principal,issue_token
from app.lab_demo import ORG,USERS,require
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Isolated lab required')
with engine.connect() as c:
    require(tuple(c.execute(text('SELECT current_database(),current_user')).one())==('aranya_lab','aranya_lab'),'Wrong database')
    for user,role in USERS.items():
        require(c.execute(text('SELECT 1 FROM users WHERE id=:u AND organization_id=:o AND role=:r AND active=true'),dict(u=user,o=ORG,r=role.value)).first(),'Fixture missing')
print(json.dumps({u:issue_token(Principal(u,ORG,r),expires_minutes=10) for u,r in USERS.items()}))
"""
    result = subprocess.run(['docker','compose','-f','compose.lab.yml','exec','-T','api','python','-c',script],
                            capture_output=True,text=True,check=True,timeout=30)
    tokens = json.loads(result.stdout)
    if set(tokens) != {'field','reviewer','it'}:
        raise RuntimeError('Unexpected fixture identities')
    return tokens

def run(page, tokens):
    stage = 'initial page'
    try:
        stage = 'neutral product entry and domain selection'
        page.goto(WEB.removesuffix('/forest'),wait_until='networkidle')
        expect(page.get_by_role('heading',name='One living ecosystem.')).to_be_visible()
        expect(page.locator('nav a[href="/forest"]')).to_be_visible()
        expect(page.locator('nav a[href="/economy"]')).to_be_visible()
        expect(page.get_by_text('Qualification in progress',exact=True)).to_be_visible()
        expect(page.get_by_label('Lab access token')).to_have_count(0)
        page.locator('nav a[href="/economy"]').click()
        expect(page.get_by_role('heading',name='Jungle se baat karo.')).to_be_visible()
        stage = 'economy authenticated entry boundary'
        expect(page.get_by_text('Pilot workspace · production HOLD',exact=True)).to_be_visible()
        expect(page.locator('main[data-economy-session="disconnected"]')).to_be_visible()
        expect(page.get_by_label('Commercial access token')).to_have_value('')
        expect(page.get_by_role('button',name='Connect',exact=True)).to_be_disabled()
        expect(page.get_by_role('button',name='Ask ARANYA',exact=True)).to_have_count(0)
        expect(page.get_by_label('Existing journey identifier')).to_have_count(0)
        expect(page.get_by_label('Review task identifier')).to_have_count(0)
        expect(page.get_by_label('Handover identifier')).to_have_count(0)
        page.get_by_label('Commercial access token').fill('invalid-candidate-fixture-token')
        page.get_by_role('button',name='Connect',exact=True).click()
        expect(page.get_by_text('Connection denied or unavailable.',exact=False)).to_be_visible()
        expect(page.locator('main[data-economy-session="disconnected"]')).to_be_visible()
        expect(page.get_by_label('Commercial access token')).to_have_value('')
        assert_no_token_storage(page,tokens)
        stage = 'return navigation to neutral entry'
        with page.expect_navigation(wait_until='domcontentloaded'):
            page.get_by_role('link',name='All ARANYA workspaces',exact=True).click()
        expect(page).to_have_url(WEB.removesuffix('/forest') + '/')
        stage = 'neutral entry heading after return navigation'
        expect(page.get_by_role('heading',name='One living ecosystem.',exact=True)).to_be_visible()
        stage = 'forest operations centre after domain selection'
        page.locator('nav a[href="/forest"]').click()
        expect(page.get_by_role('heading',name='Forest Operations Centre',exact=True)).to_be_visible()
        stage = 'jurisdiction denial'
        page.get_by_label('Unit identifier').fill('unassigned-beat')
        page.get_by_label('Lab access token').fill(tokens['field'])
        page.get_by_role('button',name='Connect',exact=True).click()
        expect(page.get_by_text('Request denied or unavailable (HTTP 404)',exact=True)).to_be_visible()
        expect(page.get_by_role('heading',name='Synthetic beat',exact=True)).to_have_count(0)
        stage = 'field connection and permission boundary'
        connected(page,tokens['field'],'field')
        expect(page.locator('[data-readiness-hold]')).to_have_text('Physical and statutory readiness: HOLD — not verified.')
        expect(page.get_by_role('button',name='Register inactive device')).to_have_count(0)
        expect(page.get_by_role('button',name='Review synthetic approval')).to_have_count(0)
        stage = 'historical measurement rendering'
        panel=page.get_by_role('region',name='Scoped equipment and measurements')
        device(page,'weather-01').get_by_role('button',name='View measurements',exact=True).click()
        panel.get_by_label('Telemetry run identifier',exact=True).fill('acceptance')
        panel.get_by_role('button',name='Load verified page',exact=True).click()
        expect(page.get_by_text('air temperature',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        stage = 'disconnect and scope cleanup'
        disconnected(page)
        assert_no_token_storage(page,tokens)
        stage = 'field cannot obtain reviewer authority by changing view'
        connected(page,tokens['field'],'review')
        expect(page.get_by_text('Dossier workspace unavailable or not granted.',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Ready for assessment')).to_have_count(0)
        expect(page.get_by_role('button',name='Support synthetic signal')).to_have_count(0)
        disconnected(page)
        stage = 'reviewer scoped spatial evidence'
        connected(page,tokens['reviewer'],'review')
        expect(page.get_by_text('Synthetic ASU-01 (asu-01) — x: 25, y: 60',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        disconnected(page)
        stage = 'IT lacks wildfire lifecycle grants'
        connected(page,tokens['it'],'lifecycle')
        expect(page.get_by_text('Lifecycle unavailable. No zero-count assumption.',exact=True)).to_be_visible()
        expect(page.locator('[data-lifecycle-action]')).to_have_count(0)
        disconnected(page)
        stage = 'IT device revocation and permission boundary'
        connected(page,tokens['it'],'equipment')
        expect(page.locator('[data-readiness-dossiers]').get_by_text('Not requested in equipment mode.',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='View measurements')).to_have_count(0)
        expect(page.get_by_role('button',name='Review synthetic approval')).to_have_count(0)
        device(page,'weather-01').get_by_role('button',name='Review revocation').click()
        expect(page.get_by_role('heading',name='Confirm terminal revocation')).to_be_visible()
        page.get_by_role('button',name='Confirm revocation',exact=True).click()
        expect(page.get_by_text('Synthetic device decision recorded',exact=True)).to_be_visible()
        expect(device(page,'weather-01').get_by_text('Credential: REVOKED',exact=True)).to_be_visible()
        disconnected(page)
        stage = 'historical evidence preserved after revocation'
        connected(page,tokens['field'],'field')
        panel=page.get_by_role('region',name='Scoped equipment and measurements')
        device(page,'weather-01').get_by_role('button',name='View measurements',exact=True).click()
        panel.get_by_label('Telemetry run identifier',exact=True).fill('acceptance')
        panel.get_by_role('button',name='Load verified page',exact=True).click()
        expect(page.get_by_text('air temperature',exact=True)).to_be_visible()
        assert_no_token_storage(page,tokens)
        disconnected(page)
        assert_no_token_storage(page,tokens)
    except Exception as error:
        # Safe diagnostics only: no page text, form values, tokens, cookies or response bodies.
        path = page.url.split('?',1)[0].split('#',1)[0]
        raise RuntimeError('Patched candidate browser acceptance failed at: '+stage+
            ' ('+type(error).__name__+', path='+path+')') from None

if __name__=='__main__':
    tokens=tokens_for_fixture()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page(viewport={'width':390,'height':844})
            page.set_default_timeout(15000)
            expect.set_options(timeout=15000)
            run(page,tokens)
            print('PATCHED_FRONTEND_BROWSER_ACCEPTANCE_PASSED: field, reviewer, IT, denial, revocation, historical evidence, cleanup; synthetic only')
        finally:
            browser.close()
