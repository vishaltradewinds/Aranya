"""Real HTTP and PostgreSQL acceptance; no interception or production credentials."""
import json
import subprocess
from playwright.sync_api import sync_playwright,expect

CONTAINER="aranya-forest-identity-browser"
WEB="http://127.0.0.1:3000/forest/administration"
API="http://127.0.0.1:8000"
RID="synthetic-fi-auth-login-reactivate"
def command(script):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",script],
        check=True,capture_output=True,text=True,timeout=30).stdout

def main():
    tokens=json.loads(command("from pathlib import Path; p=Path('/tmp/aranya-forest-identity-browser-tokens.json'); print(p.read_text()); p.unlink()"))
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ctx=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=ctx.new_page()
        page.goto(WEB)
        expect(page.get_by_role("heading",name="Stakeholder identity administration")).to_be_visible();checks+=1
        def connect(token,allowed):
            page.get_by_label("Administration lab access token").fill(token)
            page.get_by_role("button",name="Connect identity administration",exact=True).click()
            if allowed:expect(page.get_by_role("region",name="Canonical identity status")).to_be_visible()
            else:
                expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_have_text("Identity status denied or unavailable. Reconnect with a qualified laboratory credential.")
                expect(page.get_by_role("region",name="Canonical identity status")).to_have_count(0)
            expect(page.get_by_label("Administration lab access token")).to_have_value("")
        connect("invalid",False);checks+=1
        connect(tokens["unauthorized"],False);checks+=1
        connect(tokens["initiator"],True);checks+=1
        expect(page.get_by_text("Executed — receipt recorded",exact=True)).to_be_visible();checks+=1
        expect(page.get_by_text("Active · Epoch: 2",exact=True)).to_be_visible();checks+=1
        receipts=page.get_by_role("region",name="Historical lifecycle receipts")
        expect(receipts.locator("article")).to_have_count(3);checks+=1
        for label in ("ENROLL","REVOKE","REACTIVATE"):
            expect(receipts.get_by_role("heading",name=label,exact=True)).to_be_visible();checks+=1
        page.get_by_role("button",name="Disconnect identity administration",exact=True).click()
        expect(receipts).to_have_count(0);checks+=1
        connect(tokens["approver"],True);checks+=1
        path=API+"/fixture/forest/administration/"+RID
        response=ctx.request.post(path+"/approve",params={"organization":"synthetic-fi-org","target":"synthetic-fi-target","digest":"a"*64},headers={"Authorization":"Bearer "+tokens["approver"]})
        assert response.status==404;checks+=1
        response=ctx.request.post(path+"/status",params={"organization":"synthetic-fi-org","target":"synthetic-fi-target"},headers={"Authorization":"Bearer "+tokens["approver"]})
        assert response.status==405;checks+=1
        # Change only the fixture approver's delegation via the independent owner.
        command("""from app.db import engine,RUNTIME
from app.db_security_probe import identity,require
from sqlalchemy import text
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Disposable lab required')
with engine.begin() as c:
    identity(c)
    require(c.execute(text("UPDATE public.forest_identity_authorities SET active=false WHERE id='synthetic-fi-auth-login-reactivate-b' AND active")).rowcount==1,'Wrong fixture delegation')
""")
        page.get_by_role("button",name="Refresh identity status",exact=True).click()
        expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_have_text("Identity status denied or unavailable. Reconnect with a qualified laboratory credential.");checks+=1
        expect(receipts).to_have_count(0);checks+=1
        expect(page.get_by_role("region",name="Canonical identity status")).to_have_count(0);checks+=1
        expect(page.get_by_label("Administration lab access token")).to_have_value("");checks+=1
        connect(tokens["initiator"],True);checks+=1
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        ctx.close();browser.close()
    print(json.dumps({"forest_identity_live_browser_checks":checks,"intercepted_api":False,"production_authorized":False}))

if __name__=="__main__":main()
