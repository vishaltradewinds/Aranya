"""Live governed recording through Chromium; no API interception."""
import json
from playwright.sync_api import sync_playwright,expect
from forest_identity_admin_live_browser import WEB,API,RID,command

def main():
    tokens=json.loads(command("from pathlib import Path; p=Path('/tmp/aranya-forest-identity-browser-tokens.json'); print(p.read_text()); p.unlink()"))
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ctx=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=ctx.new_page()
        page.goto(WEB)
        panel=page.get_by_role("region",name="Governed recording controls",exact=True)
        status=page.get_by_role("region",name="Canonical identity status",exact=True)
        receipts=page.get_by_role("region",name="Historical lifecycle receipts",exact=True)
        alert=page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")
        def connect(token,allowed=True):
            page.get_by_label("Administration lab access token").fill(token)
            page.get_by_role("button",name="Connect identity administration",exact=True).click()
            if allowed:expect(panel).to_be_visible()
            else:
                expect(alert).to_be_visible()
                expect(panel).to_have_count(0)
            expect(page.get_by_label("Administration lab access token")).to_have_value("")
        def disconnect():
            page.get_by_role("button",name="Disconnect identity administration",exact=True).click()
            expect(panel).to_have_count(0)
            expect(status).to_have_count(0)
        def digest():
            value=status.get_by_text("Request digest:",exact=False).inner_text().split(": ",1)[1]
            assert len(value)==64 and all(ch in "0123456789abcdef" for ch in value)
            return value
        connect(tokens["unauthorized"],False);checks+=1
        connect(tokens["approver"])
        expect(panel.get_by_role("button")).to_have_count(0);checks+=1
        expect(page.get_by_text("Prepared — not recorded",exact=True)).to_be_visible();checks+=1
        disconnect()
        connect(tokens["initiator"])
        confirmed=digest()
        btn=panel.get_by_role("button",name="Record confirmed request",exact=True)
        expect(btn).to_be_disabled();checks+=1
        page.get_by_label("Confirm exact request digest").fill("0"*64 if confirmed!="0"*64 else "f"*64)
        expect(btn).to_be_disabled();checks+=1
        page.get_by_label("Confirm exact request digest").fill(confirmed)
        expect(btn).to_be_enabled();btn.click()
        expect(page.get_by_text("Request recorded — awaiting approval",exact=True)).to_be_visible();checks+=1
        expect(panel.get_by_role("button")).to_have_count(0);checks+=1
        path=API+"/fixture/forest/administration/"+RID
        query={"organization":"synthetic-fi-org","target":"synthetic-fi-target","digest":confirmed}
        def post(suffix,token):
            return ctx.request.post(path+suffix,params=query,headers={"Authorization":"Bearer "+token}).status
        assert post("/approve",tokens["initiator"])==401;checks+=1
        assert post("/request",tokens["initiator"])==409;checks+=1
        disconnect()
        connect(tokens["approver"])
        assert digest()==confirmed;checks+=1
        btn=panel.get_by_role("button",name="Record independent approval",exact=True)
        expect(btn).to_be_disabled();checks+=1
        page.get_by_label("Confirm exact request digest").fill(confirmed)
        expect(btn).to_be_enabled();btn.click()
        expect(page.get_by_text("Approved — not executed",exact=True)).to_be_visible();checks+=1
        expect(page.get_by_text("Inactive · Epoch: 1",exact=True)).to_be_visible();checks+=1
        expect(receipts.locator("article")).to_have_count(2);checks+=1
        expect(panel.get_by_role("button")).to_have_count(0);checks+=1
        assert post("/approve",tokens["approver"])==409;checks+=1
        assert post("/execute",tokens["approver"])==404;checks+=1
        disconnect();checks+=1
        ctx.close();browser.close()
    # Signal only after all browser assertions succeeded; the process will
    # independently verify canonical rows and run the separate executor.
    command("from pathlib import Path; Path('/tmp/aranya-forest-governed-browser-complete').touch(exist_ok=False)")
    print(json.dumps({"forest_governed_live_browser_checks":checks,"intercepted_api":False,
                      "browser_execution_authorized":False,"production_authorized":False}))
if __name__=="__main__":main()
