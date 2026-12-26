"""Intercepted browser contract only; native API acceptance is separate."""
import json
from playwright.sync_api import sync_playwright,expect

WEB="http://127.0.0.1:3000/forest/administration"
ID="synthetic-fi-auth-login-reactivate"
ROWS=[dict(request_id="synthetic-fi-auth-login-"+kind,action=action,request_digest=d*64,result_digest="e"*64,
           before_epoch=i-1 if i else None,after_epoch=i,executed_at=100+i)
      for i,(kind,action,d) in enumerate((("enroll","ENROLL","a"),("revoke","REVOKE","b"),("reactivate","REACTIVATE","c")))]
def main():
    state={"deny":False,"bad":False,"stage":"APPROVED"}
    methods=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ctx=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=ctx.new_page()
        def respond(route):
            if route.request.method=="OPTIONS":
                route.fulfill(status=204,headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization","Access-Control-Allow-Methods":"GET,OPTIONS"});return
            methods.append(route.request.method)
            done=state["stage"]=="EXECUTED"
            body=dict(request_id=ID,request_digest="c"*64,organization_id="synthetic-fi-org",target_id="synthetic-fi-target",
                target_role="FOREST_FIELD",action="REACTIVATE",expected_epoch=1,current_epoch=2 if done else 1,
                active=done,state=state["stage"],history=ROWS if done else ROWS[:2],
                mutation_enabled=state["bad"],execution_authorized=False,synthetic=True,production_authorized=False)
            route.fulfill(status=401 if state["deny"] else 200,headers={"Access-Control-Allow-Origin":"*"},
                          content_type="application/json",body=json.dumps(body))
        def expose_isolated_fixture_capability(route):
            response=route.fetch()
            body=response.json()
            # The production capability contract deliberately marks this isolated
            # fixture unavailable. Override only that read-only feature in this
            # intercepted browser contract; never alter the normal backend.
            body["features"]["forest_identity_administration"]={
                "available":True,
                "mode":"simulation",
                "reason":"Synthetic intercepted fixture only; not mounted in the normal application.",
            }
            route.fulfill(response=response,json=body)
        page.route("**/api/v1/platform/capabilities",expose_isolated_fixture_capability)
        page.route("**/fixture/forest/administration/**",respond)
        page_errors=[]
        page.on("pageerror",lambda error: page_errors.append(type(error).__name__))
        response=page.goto(WEB)
        try:
            expect(page.get_by_role("heading",name="Stakeholder identity administration")).to_be_visible()
        except Exception:
            diagnostic={
                "navigation_status":response.status if response else None,
                "url":page.url,
                "title":page.title(),
                "headings":page.locator("h1,h2").all_text_contents()[:12],
                "body_excerpt":page.locator("body").inner_text()[:500],
                "page_error_types":page_errors[:8],
            }
            print("FOREST_IDENTITY_ADMIN_NAVIGATION_DIAGNOSTIC "+json.dumps(diagnostic,sort_keys=True),flush=True)
            raise
        def connect():
            page.get_by_label("Administration lab access token").fill("synthetic-browser-credential")
            page.get_by_role("button",name="Connect identity administration",exact=True).click()
        connect()
        expect(page.get_by_text("Approved — not executed",exact=True)).to_be_visible()
        expect(page.get_by_text("Inactive · Epoch: 1",exact=True)).to_be_visible()
        expect(page.get_by_role("region",name="Historical lifecycle receipts").locator("article")).to_have_count(2)
        expect(page.get_by_label("Administration lab access token")).to_have_value("")
        state["stage"]="EXECUTED"
        page.get_by_role("button",name="Refresh identity status",exact=True).click()
        expect(page.get_by_text("Executed — receipt recorded",exact=True)).to_be_visible()
        expect(page.get_by_text("Active · Epoch: 2",exact=True)).to_be_visible()
        expect(page.get_by_role("region",name="Historical lifecycle receipts").locator("article")).to_have_count(3)
        state["deny"]=True
        page.get_by_role("button",name="Refresh identity status",exact=True).click()
        expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_have_text("Identity status denied or unavailable. Reconnect with a qualified laboratory credential.")
        expect(page.get_by_role("region",name="Canonical identity status")).to_have_count(0)
        state["deny"]=False;state["bad"]=True
        connect()
        expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_have_text("Identity status denied or unavailable. Reconnect with a qualified laboratory credential.")
        expect(page.get_by_role("region",name="Historical lifecycle receipts")).to_have_count(0)
        state["bad"]=False
        connect()
        expect(page.get_by_role("region",name="Canonical identity status")).to_be_visible()
        page.get_by_role("button",name="Disconnect identity administration",exact=True).click()
        expect(page.get_by_role("region",name="Canonical identity status")).to_have_count(0)
        expect(page.get_by_label("Administration lab access token")).to_have_value("")
        assert methods and set(methods)=={"GET"}
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        ctx.close();browser.close()
    print("FOREST_IDENTITY_ADMIN_BROWSER_CONTRACT passed (intercepted, read-only)")

if __name__=="__main__":main()
