"""Real browser HTTP requests to a disposable RLS-protected PostgreSQL service."""
import json,subprocess
from playwright.sync_api import sync_playwright,expect

CONTAINER="aranya-identity-browser"
WEB="http://127.0.0.1:3000/economy/administration"
API="http://127.0.0.1:8000"

def command(script):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",script],check=True,capture_output=True,text=True,timeout=30).stdout

def main():
    tokens=json.loads(command("from pathlib import Path; p=Path('/tmp/aranya-identity-browser-tokens.json'); print(p.read_text()); p.unlink()"))
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        page.goto(WEB)
        expect(page.get_by_role("heading",name="Stakeholder administration")).to_be_visible();checks+=1
        def login(token,accepted):
            page.get_by_label("Administration access token").fill(token)
            page.get_by_role("button",name="Connect administration").click()
            if accepted:
                expect(page.get_by_role("region",name="Authorized administration requests")).to_be_visible()
            else:
                expect(page.get_by_role("status")).to_contain_text("Access denied")
                expect(page.get_by_label("Administration access token")).to_have_value("")
        login(tokens["stale"],False);checks+=1
        login(tokens["foreign"],False);checks+=1
        login(tokens["valid"],True);checks+=1
        expect(page.get_by_role("button",name="REVOKE · EXECUTED",exact=False)).to_be_visible();checks+=1
        expect(page.get_by_role("button",name="ACTIVATE · PENDING",exact=False)).to_be_visible();checks+=1
        expect(page.get_by_text("browser-hidden",exact=False)).to_have_count(0);checks+=1
        expect(page.get_by_text("browser-foreign",exact=False)).to_have_count(0);checks+=1
        page.get_by_role("button",name="ACTIVATE · PENDING",exact=False).click()
        expect(page.get_by_role("button",name="Recover execution receipt")).to_be_disabled();checks+=1
        page.get_by_role("button",name="REVOKE · EXECUTED",exact=False).click()
        page.get_by_role("button",name="Recover execution receipt").click()
        expect(page.get_by_role("region",name="Verified receipt response")).to_be_visible();checks+=1
        expect(page.get_by_text("Epoch: 3 → 4")).to_be_visible();checks+=1
        # Revoke authority through the fixture owner, never the browser role.
        command("""from app.db import engine,RUNTIME
from sqlalchemy import create_engine,text
assert RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test'
e=create_engine(engine.url.set(database='aranya_identity_browser_fixture'))
with e.begin() as c:
    assert c.execute(text('SELECT current_database()')).scalar_one()=='aranya_identity_browser_fixture'
    assert c.execute(text("UPDATE public.commercial_identity_authorities SET active=false WHERE user_id='browser-identity-admin'")).rowcount==2
e.dispose()
""")
        page.get_by_role("button",name="Refresh requests").click()
        expect(page.get_by_role("status")).to_contain_text("Access denied");checks+=1
        expect(page.get_by_role("region",name="Verified receipt response")).to_have_count(0);checks+=1
        expect(page.get_by_role("region",name="Authorized administration requests")).to_have_count(0);checks+=1
        expect(page.get_by_label("Administration access token")).to_have_value("");checks+=1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth");checks+=1
        context.close();browser.close()
    print(json.dumps({"identity_live_browser_checks":checks,"intercepted_api":False,"production_authorized":False}))

if __name__=="__main__":
    main()
