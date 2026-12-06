"""Read-only reviewer grant dashboard contract; intercepted synthetic API."""
import json,time
from playwright.sync_api import sync_playwright,expect
WEB="http://127.0.0.1:3000/economy/administration"
def main():
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        state={"deny":False,"bad":False,"empty":False,"bad_history":False}
        methods=[]
        def respond(route):
            if route.request.method=="OPTIONS":
                route.fulfill(status=204,headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization","Access-Control-Allow-Methods":"GET,OPTIONS"})
                return
            methods.append(route.request.method)
            if "/history/" in route.request.url:
                history=dict(access_profile="REVIEW_GRANT_HISTORY_LAB",task_id="synthetic-task",documentary_receipts=2,
                    linked_receipts=1,unlinked_receipts=1,exact_structural_bindings=1,inconsistent_bindings=0,
                    linked_current_grant_inactive=1,linked_newer_current_version=1,mutation_enabled=False,
                    historical_authority_verified=state["bad_history"],legacy_backfill_authorized=False,production_authorized=False)
                route.fulfill(status=403 if state["deny"] else 200,headers={"Access-Control-Allow-Origin":"*"},content_type="application/json",body=json.dumps(history))
                return
            row=dict(id="grant-r1",task_id="synthetic-task",reviewer_id="synthetic-reviewer",action="ISSUE",authority_ref="synthetic-authority",
                expected_version=0,expected_grant_digest="a"*64,request_digest="b"*64,created_at="2026-12-06T00:00:00Z",expires_at="2026-12-06T00:05:00Z",state="EXECUTED",
                receipt=dict(request_id="wrong" if state["bad"] else "grant-r1",request_digest="b"*64,before_version=0,before_digest="a"*64,after_version=1,after_digest="c"*64,executed_at="2026-12-06T00:01:00Z"))
            profile=dict(access_profile="REVIEW_GRANT_READ_LAB",production_authorized=False,mutation_enabled=False,session_expires=int(time.time())+120,requests=[] if state["empty"] else [row])
            route.fulfill(status=403 if state["deny"] else 200,headers={"Access-Control-Allow-Origin":"*"},content_type="application/json",body=json.dumps(profile))
        page.route("**/api/v1/reviewer-grants/**",respond)
        page.goto(WEB)
        panel=page.get_by_role("region",name="Reviewer grant administration")
        expect(panel).to_be_visible();checks+=1
        def connect():
            panel.get_by_label("Reviewer grant access token").fill("synthetic-grant-token")
            panel.get_by_role("button",name="Connect reviewer grants").click()
        connect()
        expect(panel.get_by_role("button",name="ISSUE · EXECUTED",exact=False)).to_be_visible();checks+=1
        panel.get_by_role("button",name="ISSUE · EXECUTED",exact=False).click()
        expect(panel.get_by_text("Grant version: 0 → 1")).to_be_visible();checks+=1
        expect(panel.get_by_text("After digest: "+"c"*64)).to_be_visible();checks+=1
        expect(panel.get_by_role("button",name="Approve independently")).to_have_count(0);checks+=1
        panel.get_by_role("button",name="Load documentary history").click()
        hist=panel.get_by_role("region",name="Documentary grant history")
        expect(hist.get_by_text("Exact structural bindings: 1")).to_be_visible();checks+=1
        expect(hist.get_by_text("Unlinked receipts: 1")).to_be_visible();checks+=1
        expect(hist.get_by_text("Linked newer current version: 1")).to_be_visible();checks+=1
        state["bad_history"]=True
        panel.get_by_role("button",name="Load documentary history").click()
        expect(panel.get_by_text("Reviewer grant history unavailable or response invalid. Records cleared.")).to_be_visible();checks+=1
        expect(hist).to_have_count(0);checks+=1
        state["bad_history"]=False
        connect()
        expect(panel.get_by_role("button",name="ISSUE · EXECUTED",exact=False)).to_be_visible()
        state["empty"]=True
        panel.get_by_role("button",name="Refresh reviewer grants").click()
        expect(panel.get_by_text("No authorized reviewer grant requests returned.")).to_be_visible();checks+=1
        expect(panel.get_by_role("region",name="Selected reviewer grant")).to_have_count(0);checks+=1
        state["deny"]=True
        panel.get_by_role("button",name="Refresh reviewer grants").click()
        expect(panel.get_by_text("Reviewer grant access denied. Records cleared.")).to_be_visible();checks+=1
        expect(panel.get_by_label("Reviewer grant access token")).to_have_value("");checks+=1
        state.update(deny=False,empty=False,bad=True)
        connect()
        expect(panel.get_by_text("Reviewer grant service unavailable or response invalid. Records cleared.")).to_be_visible();checks+=1
        assert set(methods)=={"GET"};checks+=1
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        assert page.evaluate("!JSON.stringify({...localStorage,...sessionStorage}).includes('synthetic-grant-token')");checks+=1
        context.close();browser.close()
    print(json.dumps({"reviewer_grant_browser_contract_checks":checks,"intercepted_api":True,"production_authorized":False}))
if __name__=="__main__":main()
