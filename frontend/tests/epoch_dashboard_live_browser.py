"""Live browser qualification with the real application; no API interception."""
import json
import subprocess
from playwright.sync_api import sync_playwright,expect

CONTAINER="aranya-epoch-browser"
WEB="http://127.0.0.1:3000/economy"
def command(code):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",code],capture_output=True,text=True,check=True,timeout=30).stdout
def main():
    tokens=json.loads(command("from pathlib import Path; p=Path('/tmp/aranya-epoch-browser-tokens.json'); print(p.read_text()); p.unlink()"))
    checks=0
    methods=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        page.on("request",lambda req:methods.append(req.method) if "/api/v1/" in req.url else None)
        page.goto(WEB)
        def login(token,ok=True):
            page.get_by_label("Commercial access token").fill(token)
            page.get_by_role("button",name="Connect",exact=True).click()
            if ok:
                expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_be_visible()
            else:
                expect(page.get_by_text("Connection denied or unavailable. Use an existing authorized commercial access token.",exact=True)).to_be_visible()
                expect(page.get_by_label("Commercial access token")).to_have_value("")
        def open_record(record):
            page.get_by_label("Existing journey identifier").fill(record["journey_id"])
            page.get_by_role("button",name="Open journey").click()
            expect(page.get_by_role("button",name="Find journey tasks")).to_be_visible()
            page.get_by_label("Existing task identifier").fill(record["task_id"])
            page.get_by_role("button",name="Open task").click()
            expect(page.get_by_role("button",name="Recover saved task records")).to_be_visible()
        login(tokens["stale"],False);checks+=1
        login(tokens["owner"]);checks+=1
        page.get_by_label("Tell ARANYA what you need").fill("Synthetic browser intent")
        expect(page.get_by_role("button",name="Create journey")).to_be_disabled();checks+=1
        expect(page.get_by_role("button",name="Ask ARANYA")).to_be_disabled();checks+=1
        open_record(tokens["owner_record"]);checks+=1
        expect(page.get_by_role("button",name="Accept work")).to_be_disabled();checks+=1
        page.get_by_role("button",name="Recover saved task records").click()
        expect(page.get_by_role("button",name="Recover saved task records")).to_be_enabled();checks+=1
        command("from app.commercial_epoch_browser_lab import state; state(False,4)")
        page.get_by_role("button",name="Find my journeys").click()
        expect(page.get_by_label("Commercial access token")).to_have_value("");checks+=1
        expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_have_count(0);checks+=1
        expect(page.get_by_role("button",name="Recover saved task records")).to_have_count(0);checks+=1
        command("from app.commercial_epoch_browser_lab import state; state(True,5)")
        login(tokens["owner"],False);checks+=1
        login(tokens["fresh"]);checks+=1
        open_record(tokens["owner_record"]);checks+=1
        page.get_by_role("button",name="Disconnect and clear workspace").click()
        login(tokens["foreign"]);checks+=1
        open_record(tokens["foreign_record"]);checks+=1
        page.get_by_label("Existing journey identifier").fill(tokens["owner_record"]["journey_id"])
        page.get_by_role("button",name="Open journey").click()
        expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible();checks+=1
        assert set(methods)<={"GET","OPTIONS"} and "GET" in methods;checks+=1
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        assert page.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");checks+=1
        context.close();browser.close()
    print(json.dumps({"epoch_dashboard_live_checks":checks,"intercepted_api":False,"production_authorized":False}))
if __name__=="__main__":
    main()
