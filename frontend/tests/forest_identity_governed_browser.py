"""Intercepted governed browser contract; not live mutation acceptance."""
import json
import time
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
from forest_identity_admin_browser import WEB,ID,ROWS

def main():
    state={"stage":"PREPARED","deny":False,"bad":False}
    posts=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ctx=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=ctx.new_page()
        def respond(route):
            req=route.request
            headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization","Access-Control-Allow-Methods":"GET,POST,OPTIONS"}
            if req.method=="OPTIONS":route.fulfill(status=204,headers=headers);return
            actor=req.headers.get("authorization","")
            initiating=actor=="Bearer synthetic-initiator"
            stage="REQUEST" if initiating else "APPROVE"
            query=parse_qs(urlparse(req.url).query)
            assert query["organization"]==["synthetic-fi-org"] and query["target"]==["synthetic-fi-target"]
            if req.method=="POST":
                posts.append(stage)
                assert query["digest"]==["c"*64]
                assert req.url.split("?")[0].endswith("/request" if initiating else "/approve")
                if state["deny"]:
                    route.fulfill(status=409,headers=headers,body="{}");return
                assert state["stage"]==("PREPARED" if initiating else "RECORDED")
                state["stage"]="RECORDED" if initiating else "APPROVED"
                body=dict(request_id=ID,request_digest="c"*64,stage=stage,recorded=True,
                          execution_authorized=False,synthetic=True,production_authorized=False)
                route.fulfill(status=201,headers=headers,content_type="application/json",body=json.dumps(body));return
            assert req.method=="GET"
            body=dict(request_id=ID,request_digest="c"*64,organization_id="synthetic-fi-org",target_id="synthetic-fi-target",
                target_role="FOREST_FIELD",action="REACTIVATE",expected_epoch=1,current_epoch=1,active=False,
                state=state["stage"],history=ROWS[:2],mutation_enabled=True,execution_authorized=False,
                synthetic=True,production_authorized=False,access_profile="GOVERNED_FOREST_RECORDING_LAB",
                actor_id="synthetic-fi-hq-a" if initiating else "synthetic-fi-hq-b",stage=stage,session_expires=int(time.time())+120,
                can_record=initiating and state["stage"]=="PREPARED",can_approve=not initiating and state["stage"]=="RECORDED",
                can_execute=state["bad"])
            route.fulfill(status=200,headers=headers,content_type="application/json",body=json.dumps(body))
        def expose_isolated_fixture_capability(route):
            response=route.fetch()
            body=response.json()
            # This test exercises the isolated fixture only. The production
            # capability remains unavailable and the normal backend is unchanged.
            body["features"]["forest_identity_administration"]={
                "available":True,
                "mode":"simulation",
                "reason":"Synthetic intercepted fixture only; not mounted in the normal application.",
            }
            route.fulfill(response=response,json=body)
        page.route("**/api/v1/platform/capabilities",expose_isolated_fixture_capability)
        page.route("**/fixture/forest/administration/**",respond)
        page.goto(WEB)
        panel=page.get_by_role("region",name="Governed recording controls",exact=True)
        def connect(token):
            page.get_by_label("Administration lab access token").fill(token)
            page.get_by_role("button",name="Connect identity administration",exact=True).click()
        def disconnect():
            page.get_by_role("button",name="Disconnect identity administration",exact=True).click()
            expect(panel).to_have_count(0)
        connect("synthetic-approver")
        expect(panel).to_be_visible()
        expect(panel.get_by_role("button")).to_have_count(0)
        disconnect()
        connect("synthetic-initiator")
        button=panel.get_by_role("button",name="Record confirmed request",exact=True)
        expect(button).to_be_disabled()
        page.get_by_label("Confirm exact request digest").fill("f"*64)
        expect(button).to_be_disabled()
        page.get_by_label("Confirm exact request digest").fill("c"*64)
        expect(button).to_be_enabled();button.click()
        expect(page.get_by_text("Request recorded — awaiting approval",exact=True)).to_be_visible()
        expect(panel.get_by_role("button")).to_have_count(0)
        disconnect();connect("synthetic-approver")
        button=panel.get_by_role("button",name="Record independent approval",exact=True)
        expect(button).to_be_disabled()
        state["deny"]=True
        page.get_by_label("Confirm exact request digest").fill("c"*64);button.click()
        expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_have_text("Recording denied or uncertain. Reconnect and refresh canonical status before retrying.")
        expect(panel).to_have_count(0)
        state["deny"]=False;connect("synthetic-approver")
        page.get_by_label("Confirm exact request digest").fill("c"*64);button.click()
        expect(page.get_by_text("Approved — not executed",exact=True)).to_be_visible()
        expect(page.get_by_text("Inactive · Epoch: 1",exact=True)).to_be_visible()
        expect(panel.get_by_role("button")).to_have_count(0)
        expect(page.get_by_role("region",name="Historical lifecycle receipts").locator("article")).to_have_count(2)
        disconnect();state["bad"]=True;connect("synthetic-initiator")
        expect(page.get_by_role("region",name="Administration connection",exact=True).get_by_role("alert")).to_be_visible()
        expect(panel).to_have_count(0)
        assert posts==["REQUEST","APPROVE","APPROVE"]
        ctx.close();browser.close()
    print("FOREST_GOVERNED_RECORDING_BROWSER_CONTRACT passed (intercepted)")

if __name__=="__main__":main()
