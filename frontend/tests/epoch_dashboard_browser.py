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
            if req.url.endswith("/platform/capabilities"):
                unavailable={"available":False,"mode":"unavailable","reason":"Synthetic browser fixture capability not enabled."}
                features={name:dict(unavailable) for name in (
                    "forest_context","forest_observations","forest_advanced_workspaces",
                    "economy_workflows","forest_identity_administration",
                    "economy_identity_administration","credential_challenge_exchange",
                    "reviewer_grant_administration",
                )}
                features["economy_workflows"]={"available":True,"mode":"simulation",
                    "reason":"Synthetic browser fixture exposes the economy workflow contract."}
                data={"contract":"ARANYA-CAPABILITIES/1","api_version":"0.6.0",
                    "runtime":{"environment":"test","application_domain":"combined_lab",
                        "simulation":True,"release_state":"HOLD"},
                    "domains":{"forest":True,"economy":True},"features":features,
                    "authorization_notice":"Synthetic fixture only; capabilities do not grant authorization."}
            elif req.url.endswith("/ai/session"):
                data={"user_id":"synthetic","organization_id":"synthetic-org","role":"PRODUCER",
                    "access_profile":"EPOCH_READ_ONLY","mutation_enabled":False,"session_expires":int(time.time())+120}
            else:
                data={"items":[],"next_cursor":None}
            route.fulfill(status=200,headers=headers,json=data)
        page_errors=[]
        page.on("pageerror",lambda error:page_errors.append(type(error).__name__))
        page.route("**/api/v1/**",respond)
        navigation=page.goto("http://127.0.0.1:3000/economy",wait_until="domcontentloaded")
        def safe_probe(fn):
            try:return fn()
            except Exception as error:return "unavailable:"+type(error).__name__
        token_input=page.get_by_label("Commercial access token")
        form_ready=safe_probe(lambda:(token_input.wait_for(state="visible",timeout=15000),token_input.count())[1])
        if form_ready!=1:
            diagnostic={
                "form_ready":form_ready,
                "navigation_status":navigation.status if navigation else None,
                "url":safe_probe(lambda:page.url),
                "title":safe_probe(lambda:page.title()),
                "ready_state":safe_probe(lambda:page.evaluate("document.readyState")),
                "headings":safe_probe(lambda:page.locator("h1,h2").all_text_contents()),
                "input_count":safe_probe(lambda:page.locator("input").count()),
                "commercial_token_label_count":safe_probe(lambda:page.get_by_label("Commercial access token").count()),
                "input_metadata":safe_probe(lambda:[{
                    "type":item.get_attribute("type"),
                    "aria_label":item.get_attribute("aria-label"),
                    "name":item.get_attribute("name"),
                    "placeholder":item.get_attribute("placeholder"),
                    "autocomplete":item.get_attribute("autocomplete"),
                    "disabled":item.is_disabled(),
                } for item in page.locator("input").all()]),
                "page_error_types":page_errors[:10],
            }
            raise RuntimeError("Epoch dashboard initial form unavailable: "+json.dumps(diagnostic,sort_keys=True))
        token_input.fill("synthetic-epoch-token")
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
