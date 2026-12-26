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
        capability_seen={"value":False}
        page_errors=[]
        api_requests=[]
        page.on("pageerror",lambda error:page_errors.append(type(error).__name__))
        page.on("request",lambda req:api_requests.append({"method":req.method,"path":req.url.split("/api/v1")[-1].split("?")[0]}) if "/api/v1/" in req.url else None)
        def respond(route):
            req=route.request
            headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization,content-type","Access-Control-Allow-Methods":"GET,OPTIONS"}
            if req.method=="OPTIONS":
                route.fulfill(status=204,headers=headers)
                return
            if req.url.split("?")[0].rstrip("/").endswith("/platform/capabilities"):
                capability_seen["value"]=True
                unavailable={"available":False,"mode":"unavailable","reason":"Synthetic browser fixture capability not enabled."}
                features={name:dict(unavailable) for name in (
                    "forest_context","forest_observations","forest_advanced_workspaces",
                    "economy_workflows","forest_identity_administration",
                    "economy_identity_administration","credential_challenge_exchange",
                    "reviewer_grant_administration",
                )}
                features["economy_workflows"]={"available":True,"mode":"simulation",
                    "reason":"Synthetic browser fixture exposes the economy workspace contract."}
                features["economy_identity_administration"]={"available":True,"mode":"simulation",
                    "reason":"Synthetic browser fixture exposes the identity administration contract."}
                data={"contract":"ARANYA-CAPABILITIES/1","api_version":"0.6.0",
                    "runtime":{"environment":"test","application_domain":"combined_lab",
                        "simulation":True,"release_state":"HOLD"},
                    "domains":{"forest":True,"economy":True},"features":features,
                    "authorization_notice":"Synthetic fixture only; capabilities do not grant authorization."}
                route.fulfill(status=200,headers=headers,content_type="application/json",body=json.dumps(data))
                return
            methods.append(req.method)
            status=403 if state["deny"] else 200
            data=({"request_id":"wrong",**{k:v for k,v in RECEIPT.items() if k!="request_id"}} if state["malformed"] else RECEIPT) if req.url.endswith("/receipt") else {"requests":ROWS,"mutation_enabled":False}
            route.fulfill(status=status,headers={"Access-Control-Allow-Origin":"*"},content_type="application/json",body=json.dumps(data))
        context.route("**/api/v1/platform/capabilities*",respond)
        context.route("**/api/v1/identity/**",respond)
        navigation=page.goto(WEB,wait_until="domcontentloaded")
        try:
            page.get_by_role("heading",name="Stakeholder administration").wait_for(state="visible",timeout=15000)
        except Exception as exc:
            diagnostic={"navigation_status":navigation.status if navigation else None,"final_url":page.url,
                "title":page.title(),"ready_state":page.evaluate("document.readyState"),
                "headings":page.locator("h1,h2").all_text_contents()[:10],
                "capability_intercepted":capability_seen["value"],"page_error_types":page_errors[:10],
                "api_request_paths":api_requests[-20:],"body_excerpt":page.locator("body").inner_text()[:600]}
            raise AssertionError("Identity administration dashboard unavailable: "+json.dumps(diagnostic)) from exc
        assert capability_seen["value"];checks+=1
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
