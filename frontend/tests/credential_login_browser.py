"""Intercepted contract only: provider challenge -> issued credential -> existing session."""
import json,time
from playwright.sync_api import sync_playwright,expect
def main():
    checks=0;calls=[];state={"deny":False}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        def respond(route):
            req=route.request
            headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization,content-type","Access-Control-Allow-Methods":"GET,POST,OPTIONS"}
            if req.method=="OPTIONS":route.fulfill(status=204,headers=headers);return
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
                features["credential_challenge_exchange"]={"available":True,"mode":"simulation",
                    "reason":"Synthetic browser fixture exposes the provider challenge contract."}
                data={"contract":"ARANYA-CAPABILITIES/1","api_version":"0.6.0",
                    "runtime":{"environment":"test","application_domain":"combined_lab",
                        "simulation":True,"release_state":"HOLD"},
                    "domains":{"forest":True,"economy":True},"features":features,
                    "authorization_notice":"Synthetic fixture only; capabilities do not grant authorization."}
                route.fulfill(status=200,headers=headers,json=data);return
            calls.append((req.method,req.url.split("/api/v1")[-1]))
            if req.url.endswith("/credential/challenge"):
                assert req.post_data_json=={} and "authorization" not in req.headers
                data={"nonce":"a"*64,"expires_at":int(time.time())+120,"production_authorized":False}
            elif req.url.endswith("/credential/exchange"):
                assert req.post_data_json=={"assertion":"synthetic-provider-assertion"} and "authorization" not in req.headers
                data={"access_token":"synthetic-issued-token","expires_at":int(time.time())+300,"production_authorized":False}
            elif req.url.endswith("/ai/session"):
                assert req.headers["authorization"]=="Bearer synthetic-issued-token"
                data={"user_id":"synthetic","organization_id":"synthetic-org","role":"PRODUCER","access_profile":"EPOCH_READ_ONLY","mutation_enabled":False,"session_expires":int(time.time())+120}
            else:
                if state["deny"]:route.fulfill(status=403,headers=headers,json={"detail":"revoked"});return
                data={"items":[],"next_cursor":None}
            route.fulfill(status=201 if req.url.endswith("/challenge") else 200,headers=headers,json=data)
        page.route("**/api/v1/**",respond)
        page.goto("http://127.0.0.1:3000/economy",wait_until="domcontentloaded")
        challenge_button=page.get_by_role("button",name="Request authentication challenge")
        challenge_button.wait_for(state="visible",timeout=15000)
        assert not calls;checks+=1
        challenge_button.click()
        expect(page.get_by_text("Challenge: "+"a"*64,exact=True)).to_be_visible();checks+=1
        expect(page.get_by_role("button",name="Exchange assertion and connect")).to_be_disabled();checks+=1
        page.get_by_label("Signed provider assertion").fill("synthetic-provider-assertion")
        page.get_by_role("button",name="Exchange assertion and connect").click()
        expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_be_visible();checks+=1
        expect(page.get_by_label("Signed provider assertion")).to_have_count(0);checks+=1
        page.get_by_label("Tell ARANYA what you need").fill("Synthetic")
        expect(page.get_by_role("button",name="Create journey")).to_be_disabled();checks+=1
        state["deny"]=True
        page.get_by_role("button",name="Find my journeys").click()
        expect(page.get_by_label("Commercial access token")).to_have_value("");checks+=1
        expect(page.get_by_text("READ-ONLY EPOCH SESSION")).to_have_count(0);checks+=1
        assert calls[:3]==[("POST","/identity/credential/challenge"),("POST","/identity/credential/exchange"),("GET","/ai/session")];checks+=1
        assert page.evaluate("!JSON.stringify({...localStorage,...sessionStorage}).includes('synthetic-issued-token')");checks+=1
        context.close();browser.close()
    print(json.dumps({"credential_login_browser_contract_checks":checks,"mocked_api":True,"production_authorized":False}))
if __name__=="__main__":main()
