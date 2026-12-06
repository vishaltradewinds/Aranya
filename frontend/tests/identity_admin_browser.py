"""Browser contract test with intercepted synthetic API responses, not live auth."""
import json
from playwright.sync_api import sync_playwright,expect

WEB="http://127.0.0.1:3000/economy/administration"
ROWS=[{"id":"r1","action":"REVOKE","target_id":"synthetic-user","state":"EXECUTED",
       "created_at":"2026-12-06T00:00:00Z","expires_at":"2026-12-06T01:00:00Z"},
      {"id":"r2","action":"ACTIVATE","target_id":"synthetic-user","state":"PENDING",
       "created_at":"2026-12-06T00:00:00Z","expires_at":"2026-12-06T01:00:00Z"}]
RECEIPT={"request_id":"r1","target_id":"synthetic-user","request_digest":"a"*64,
         "result_digest":"b"*64,"before_epoch":3,"after_epoch":4,"executed_at":"2026-12-06T00:01:00Z"}

def main():
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        state={"deny":False,"malformed":False}
        methods=[]
        def respond(route):
            req=route.request
            if req.method=="OPTIONS":
                route.fulfill(status=204,headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization","Access-Control-Allow-Methods":"GET,OPTIONS"})
                return
            methods.append(req.method)
            status=403 if state["deny"] else 200
            data=({"request_id":"wrong",**{k:v for k,v in RECEIPT.items() if k!="request_id"}} if state["malformed"] else RECEIPT) if req.url.endswith("/receipt") else {"requests":ROWS,"mutation_enabled":False}
            route.fulfill(status=status,headers={"Access-Control-Allow-Origin":"*"},content_type="application/json",body=json.dumps(data))
        page.route("**/api/v1/identity/**",respond)
        page.goto(WEB)
        expect(page.get_by_role("heading",name="Stakeholder administration")).to_be_visible();checks+=1
        expect(page.get_by_text("READ-ONLY QUALIFICATION CANDIDATE")).to_be_visible();checks+=1
        def connect():
            page.get_by_label("Administration access token").fill("synthetic-browser-token")
            page.get_by_role("button",name="Connect administration").click()
            expect(page.get_by_role("region",name="Authorized administration requests")).to_be_visible()
        connect();checks+=1
        expect(page.get_by_role("button",name="REVOKE · EXECUTED",exact=False)).to_be_visible();checks+=1
        page.get_by_role("button",name="ACTIVATE · PENDING",exact=False).click()
        expect(page.get_by_role("button",name="Recover execution receipt")).to_be_disabled();checks+=1
        page.get_by_role("button",name="REVOKE · EXECUTED",exact=False).click()
        page.get_by_role("button",name="Recover execution receipt").click()
        expect(page.get_by_role("region",name="Verified receipt response")).to_be_visible();checks+=1
        expect(page.get_by_text("Epoch: 3 → 4")).to_be_visible();checks+=1
        page.get_by_role("button",name="Disconnect administration").click()
        expect(page.get_by_label("Administration access token")).to_have_value("");checks+=1
        expect(page.get_by_role("region",name="Verified receipt response")).to_have_count(0);checks+=1
        connect()
        state["deny"]=True
        page.get_by_role("button",name="Refresh requests").click()
        expect(page.get_by_role("status")).to_contain_text("Access denied");checks+=1
        expect(page.get_by_role("region",name="Authorized administration requests")).to_have_count(0);checks+=1
        state["deny"]=False
        connect()
        state["malformed"]=True
        page.get_by_role("button",name="REVOKE · EXECUTED",exact=False).click()
        page.get_by_role("button",name="Recover execution receipt").click()
        expect(page.get_by_role("status")).to_contain_text("response invalid");checks+=1
        expect(page.get_by_role("region",name="Verified receipt response")).to_have_count(0);checks+=1
        assert set(methods)=={"GET"};checks+=1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth");checks+=1
        assert page.evaluate("!JSON.stringify({...localStorage,...sessionStorage}).includes('synthetic-browser-token')");checks+=1
        context.close();browser.close()
    print(json.dumps({"identity_browser_contract_checks":checks,"mocked_api":True,"production_authorized":False}))

if __name__=="__main__":
    main()
