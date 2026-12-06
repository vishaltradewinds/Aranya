"""Intercepted browser contract for the server-declared read-only epoch session."""
import json,time
from playwright.sync_api import sync_playwright,expect
def main():
    checks=0
    state={"deny":False}
    methods=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        def respond(route):
            req=route.request
            headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization,content-type","Access-Control-Allow-Methods":"GET,OPTIONS"}
            if req.method=="OPTIONS":
                route.fulfill(status=204,headers=headers);return
            methods.append(req.method)
            if state["deny"]:
                route.fulfill(status=403,headers=headers,json={"detail":"revoked"});return
            if req.url.endswith("/ai/session"):
                data={"user_id":"synthetic","organization_id":"synthetic-org","role":"PRODUCER",
                    "access_profile":"EPOCH_READ_ONLY","mutation_enabled":False,"session_expires":int(time.time())+120}
            else:
                data={"items":[],"next_cursor":None}
            route.fulfill(status=200,headers=headers,json=data)
        page.route("**/api/v1/**",respond)
        page.goto("http://127.0.0.1:3000/economy")
        page.get_by_label("Commercial access token").fill("synthetic-epoch-token")
        page.get_by_role("button",name="Connect",exact=True).click()
        expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_be_visible();checks+=1
        page.get_by_label("Tell ARANYA what you need").fill("Synthetic intent")
        expect(page.get_by_role("button",name="Create journey")).to_be_disabled();checks+=1
        expect(page.get_by_role("button",name="Ask ARANYA")).to_be_disabled();checks+=1
        page.get_by_role("button",name="Find my journeys").click()
        expect(page.get_by_text("No journeys on this page.")).to_be_visible();checks+=1
        page.get_by_role("button",name="Receive handover").click()
        page.get_by_role("button",name="Find my incoming handovers").click()
        expect(page.get_by_text("No incoming handovers on this page.")).to_be_visible();checks+=1
        state["deny"]=True
        page.get_by_role("button",name="Find my incoming handovers").click()
        expect(page.get_by_label("Commercial access token")).to_have_value("");checks+=1
        expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_have_count(0);checks+=1
        expect(page.get_by_text("No incoming handovers on this page.")).to_have_count(0);checks+=1
        assert methods and set(methods)=={"GET"};checks+=1
        assert page.evaluate("!JSON.stringify({...localStorage,...sessionStorage}).includes('synthetic-epoch-token')");checks+=1
        context.close();browser.close()
    print(json.dumps({"epoch_dashboard_contract_checks":checks,"mocked_api":True,"production_authorized":False}))
if __name__=="__main__":
    main()
