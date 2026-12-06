"""Live browser dual-control lifecycle qualification without API interception."""
import json,subprocess
from playwright.sync_api import sync_playwright,expect
CONTAINER="aranya-governed-admin-browser"
WEB="http://127.0.0.1:3000/economy/administration"
def call(code):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",code],capture_output=True,text=True,check=True,timeout=30).stdout
def main():
    data=json.loads(call("from pathlib import Path; p=Path('/tmp/aranya-governed-admin-browser.json'); print(p.read_text()); p.unlink()"))
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ca=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        cb=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        a=ca.new_page();b=cb.new_page()
        cs=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        stakeholder=cs.new_page()
        stakeholder.goto("http://127.0.0.1:3000/economy")
        login_checks=0
        def provider_login(status):
            nonlocal login_checks
            with stakeholder.expect_response(lambda r:r.url.endswith("/credential/challenge") and r.request.method=="POST") as challenge:
                stakeholder.get_by_role("button",name="Request authentication challenge").click()
            assert challenge.value.status==201
            nonce=challenge.value.json()["nonce"]
            expect(stakeholder.get_by_text("Challenge: "+nonce,exact=True)).to_be_visible()
            signed=call("from app.commercial_identity_governed_browser_lab import assertion; print(assertion("+repr(nonce)+"))").strip()
            stakeholder.get_by_label("Signed provider assertion").fill(signed)
            with stakeholder.expect_response(lambda r:r.url.endswith("/credential/exchange") and r.request.method=="POST") as response:
                stakeholder.get_by_role("button",name="Exchange assertion and connect").click()
            assert response.value.status==status;login_checks+=2
            if status==200:
                expect(stakeholder.get_by_text("READ-ONLY EPOCH SESSION")).to_be_visible();login_checks+=1
                return response.value.json()["access_token"]
            expect(stakeholder.get_by_role("status")).to_contain_text("Credential exchange denied");login_checks+=1
            return None
        for page in (a,b):page.goto(WEB)
        def login(page,token,ok=True):
            page.get_by_label("Administration access token").fill(token)
            page.get_by_role("button",name="Connect administration").click()
            if ok:expect(page.get_by_text("GOVERNED IDENTITY LAB",exact=True)).to_be_visible()
            else:expect(page.get_by_role("status")).to_contain_text("Access denied")
        login(a,data["stale"],False);checks+=1
        login(a,data["foreign"],False);checks+=1
        login(a,data["a"]);login(b,data["b"]);checks+=2
        def refresh(page):
            with page.expect_response(lambda r:r.url.endswith("/api/v1/identity/requests") and r.request.method=="GET") as event:
                page.get_by_role("button",name="Refresh requests").click()
            assert event.value.status==200
            expect(page.get_by_role("button",name="Refresh requests")).to_be_enabled()
        def select(page,action,state):
            page.get_by_role("button",name=action+" · "+state+" Target: "+data["target"],exact=False).click()
            expect(page.get_by_role("heading",name=action+" · "+state,exact=True)).to_be_visible()
        def create(action,epoch=None):
            a.get_by_label("Request authority").select_option(label=action+" · fixture-authority")
            a.get_by_label("Target identifier").fill(data["target"])
            if action=="INVITE":
                a.get_by_label("Stakeholder role").select_option("FPO")
                a.get_by_label("Identity binding").fill(data["binding"])
            else:a.get_by_label("Expected current epoch").fill(str(epoch))
            with a.expect_response(lambda r:r.url.endswith("/api/v1/identity/requests") and r.request.method=="POST") as event:
                a.get_by_role("button",name="Create lifecycle request").click()
            assert event.value.status==201
            expect(a.get_by_role("status")).to_contain_text("Request recorded")
        def approve():
            expect(b.get_by_role("button",name="Approve independently")).to_be_disabled()
            b.get_by_role("checkbox",name="I reviewed this exact request and its digest.").check()
            b.get_by_role("button",name="Approve independently").click()
            expect(b.get_by_role("status")).to_contain_text("Independent approval recorded")
        def execute():
            a.get_by_role("checkbox",name="I reviewed this exact request and its digest.").check()
            a.get_by_role("button",name="Execute approved request").click()
            expect(a.get_by_role("status")).to_contain_text("Execution recorded")
        def receipt(action,before,after):
            select(a,action,"EXECUTED")
            a.get_by_role("button",name="Recover execution receipt").click()
            expect(a.get_by_role("heading",name="Historical execution receipt")).to_be_visible()
            expect(a.get_by_text("Epoch: "+before+" → "+str(after),exact=True)).to_be_visible()
        create("INVITE");checks+=1
        select(a,"INVITE","PENDING")
        expect(a.get_by_role("button",name="Approve independently")).to_be_disabled();checks+=1
        expect(a.get_by_role("button",name="Execute approved request")).to_be_disabled();checks+=1
        refresh(b);select(b,"INVITE","PENDING")
        expect(b.get_by_role("checkbox")).to_be_disabled();checks+=1
        call("from app.commercial_identity_governed_browser_lab import proof; proof()")
        refresh(b);select(b,"INVITE","PENDING")
        expect(b.get_by_text("Requested role: FPO",exact=True)).to_be_visible();checks+=1
        approve();checks+=1
        select(b,"INVITE","APPROVED")
        expect(b.get_by_role("button",name="Execute approved request")).to_be_disabled();checks+=1
        refresh(a);select(a,"INVITE","APPROVED");execute();checks+=1
        receipt("INVITE","Initial enrollment",0);checks+=1
        call("from app.commercial_identity_governed_browser_lab import state; state(False,0,1)");checks+=1
        provider_login(403)
        issued=None
        for action,old,new,active in (("ACTIVATE",0,1,True),("REVOKE",1,2,False)):
            create(action,old);checks+=1
            select(a,action,"PENDING")
            expect(a.get_by_role("button",name="Approve independently")).to_be_disabled();checks+=1
            refresh(b);select(b,action,"PENDING");approve();checks+=1
            refresh(a);select(a,action,"APPROVED");execute();checks+=1
            receipt(action,str(old),new);checks+=1
            call("from app.commercial_identity_governed_browser_lab import state; state("+str(active)+","+str(new)+","+str(new+1)+")");checks+=1
            if active:
                issued=provider_login(200)
                stakeholder.get_by_label("Tell ARANYA what you need").fill("Synthetic intent")
                expect(stakeholder.get_by_role("button",name="Create journey")).to_be_disabled();login_checks+=1
            else:
                assert issued
                result=stakeholder.request.get("http://127.0.0.1:8000/api/v1/ai/session",headers={"Authorization":"Bearer "+issued})
                assert result.status==403;login_checks+=1
                stakeholder.reload()
                stakeholder.get_by_label("Commercial access token").fill(issued)
                stakeholder.get_by_role("button",name="Connect",exact=True).click()
                expect(stakeholder.get_by_role("status")).to_contain_text("Connection denied");login_checks+=1
                provider_login(403)
        for page in (a,b):
            assert page.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");checks+=1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        assert stakeholder.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");login_checks+=1
        assert stakeholder.evaluate("document.documentElement.scrollWidth<=innerWidth");login_checks+=1
        cs.close();ca.close();cb.close();browser.close()
    print(json.dumps({"governed_identity_live_browser_checks":checks,"live_provider_login_checks":login_checks,"intercepted_api":False,"production_authorized":False}))
if __name__=="__main__":main()
