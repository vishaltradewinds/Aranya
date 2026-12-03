"""Real Chromium gateway journey against the disposable native lab.

Runs after the existing gateway lifecycle/write probes. No private key
leaves the fixture generator; no bearer token or signed payload is logged.
"""
import json
import subprocess
from playwright.sync_api import sync_playwright,expect
from forest_browser import WEB,API,BASE,connected,disconnected,lab_tokens,assert_no_token_storage

KEY='browser-gateway-key'
GATEWAY='browser-gateway'
RUN='browser-gateway-fixture'
PATH=BASE+'/asu-sets/asu-01/gateway-keys'
PANEL='[data-gateway-workspace="true"]'

def fixture():
    script="""
import json
from sqlalchemy import text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.db import RUNTIME,engine
from app.db_security_probe import identity,require
from app.lab_demo import ORG,UNIT,SET
from app.edge_oem_capture import capture
from app.signed_oem_diagnostics import sign_capture
from app.oem_interoperability import PROFILES
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Disposable lab required')
with engine.begin() as c:
    identity(c)
    require(c.execute(text("SELECT count(*) FROM forest_gateway_keys WHERE key_id='browser-gateway-key'")).scalar_one()==0,'Fixture already used')
    for user in ('field','it','reviewer'):
        c.execute(text('INSERT INTO forest_gateway_read_grants VALUES (:o,:u,:s,:a,true) ON CONFLICT DO NOTHING'),dict(o=ORG,u=UNIT,s=SET,a=user))
    for user,action in (('field','SUBMIT'),('it','REGISTER'),('it','REVOKE'),('reviewer','APPROVE')):
        require(c.execute(text('SELECT active FROM forest_gateway_grants WHERE organization_id=:o AND unit_id=:u AND set_id=:s AND user_id=:a AND action=:action'),dict(o=ORG,u=UNIT,s=SET,a=user,action=action)).scalar_one() is True,'Missing existing native grant')
key=Ed25519PrivateKey.generate()
scope=dict(organization_id=ORG,unit_id=UNIT,set_id=SET)
record=capture(**scope,run='browser-gateway-fixture',sequence=1,profiles=list(PROFILES))
packet=sign_capture(record,**scope,actor_id='field',gateway_id='browser-gateway',key_id='browser-gateway-key',private_key=key)
print(json.dumps(dict(public_key=key.public_key().public_bytes_raw().hex(),packet=packet,capture_sha256=record['capture_sha256'])))
"""
    result=subprocess.run(['docker','compose','-f','compose.lab.yml','exec','-T','api','python','-c',script],
        capture_output=True,text=True,check=True,timeout=30)
    return json.loads(result.stdout)

def card(page):
    return page.locator(PANEL).get_by_text(GATEWAY+' · '+KEY,exact=True).locator('..')

def request(page,token,path,body=None):
    h={'Authorization':'Bearer '+token}
    return page.request.get(API+path,headers=h) if body is None else page.request.post(API+path,headers=h,data=body)

def run(page,tokens,data):
    step='initial navigation'
    try:
        page.goto(WEB,wait_until='networkidle')
        step='IT registration'
        connected(page,tokens['it'],'equipment')
        panel=page.locator(PANEL)
        expect(panel.get_by_role('button',name='Register inactive gateway',exact=True)).to_have_count(1)
        panel.get_by_role('button',name='Register inactive gateway',exact=True).click()
        panel.get_by_label('Gateway key ID',exact=True).fill(KEY)
        panel.get_by_label('Gateway identifier',exact=True).fill(GATEWAY)
        panel.get_by_label('Gateway operator ID',exact=True).fill('field')
        panel.get_by_label('Gateway Ed25519 public key (hex)',exact=True).fill(data['public_key'])
        panel.get_by_role('button',name='Register test gateway',exact=True).click()
        expect(page.get_by_text('Inactive synthetic gateway registered',exact=True)).to_be_visible()
        expect(card(page).get_by_text('Operator: field · Credential: PENDING',exact=True)).to_be_visible()
        expect(card(page).get_by_role('button',name='Approve gateway test credential',exact=True)).to_have_count(0)
        disconnected(page)
        expect(page.locator(PANEL)).to_have_count(0)
        step='pending credential rejected'
        if request(page,tokens['field'],PATH+'/'+KEY+'/diagnostics',data['packet']).status!=401:
            raise RuntimeError('Pending submission accepted')
        step='independent supervisor approval'
        connected(page,tokens['reviewer'],'review')
        card(page).get_by_role('button',name='Approve gateway test credential',exact=True).click()
        page.locator(PANEL).get_by_role('button',name='Confirm gateway decision',exact=True).click()
        expect(page.get_by_text('Gateway test credential decision recorded',exact=True)).to_be_visible()
        expect(card(page).get_by_text('Operator: field · Credential: APPROVED',exact=True)).to_be_visible()
        disconnected(page)
        step='signed receipt submitted'
        response=request(page,tokens['field'],PATH+'/'+KEY+'/diagnostics',data['packet'])
        if response.status!=201 or response.json()['capture_sha256']!=data['capture_sha256']:
            raise RuntimeError('Receipt not accepted')
        step='field historical receipt visibility'
        connected(page,tokens['field'],'field')
        summary=page.locator('[data-readiness-set="asu-01"]')
        expect(summary.get_by_text('Gateway registry: 3 visible credentials; 1 recent receipt(s).',exact=True)).to_be_visible()
        expect(summary.get_by_text('Historical gateway evidence: 3 visible keys with a verified latest receipt.',exact=True)).to_be_visible()
        expect(page.locator('[data-readiness-hold]')).to_have_text('Physical and statutory readiness: HOLD — not verified.')
        expect(card(page).get_by_text('Historical verified receipt: '+RUN+' / 1',exact=False)).to_be_visible()
        expect(page.locator(PANEL).get_by_role('button',name='Register inactive gateway')).to_have_count(0)
        expect(card(page).get_by_role('button',name='Revoke gateway test credential')).to_have_count(0)
        expect(page.locator(PANEL).get_by_text('Physical connectivity, power and local pending queue: unknown.',exact=False)).to_be_visible()
        assert_no_token_storage(page,tokens)
        disconnected(page)
        step='IT terminal revocation'
        connected(page,tokens['it'],'equipment')
        card(page).get_by_role('button',name='Revoke gateway test credential',exact=True).click()
        page.locator(PANEL).get_by_role('button',name='Confirm gateway decision',exact=True).click()
        expect(page.get_by_text('Gateway test credential decision recorded',exact=True)).to_be_visible()
        expect(card(page).get_by_text('Operator: field · Credential: REVOKED',exact=True)).to_be_visible()
        expect(card(page).get_by_role('button',name='Revoke gateway test credential')).to_have_count(0)
        disconnected(page)
        step='revoked replay rejected and evidence retained'
        if request(page,tokens['field'],PATH+'/'+KEY+'/diagnostics',data['packet']).status!=401:
            raise RuntimeError('Revoked replay accepted')
        connected(page,tokens['field'],'field')
        expect(card(page).get_by_text('Operator: field · Credential: REVOKED',exact=True)).to_be_visible()
        expect(card(page).get_by_text('Historical verified receipt: '+RUN+' / 1',exact=False)).to_be_visible()
        assert_no_token_storage(page,tokens)
        disconnected(page)
        expect(page.locator(PANEL)).to_have_count(0)
    except Exception:
        raise RuntimeError('Gateway browser acceptance failed at: '+step) from None

if __name__=='__main__':
    data=fixture();tokens=lab_tokens()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_context(viewport={'width':390,'height':844}).new_page()
            page.set_default_timeout(15000);expect.set_options(timeout=15000)
            run(page,tokens,data)
            print('Native gateway Chromium lifecycle and historical receipt acceptance passed')
        finally:browser.close()
