"""Real Chromium reviewer-grant read panel; mutations via explicit HTTP test client.
No route interception, no claim of browser mutation controls.
"""
import json,subprocess
from playwright.sync_api import sync_playwright,expect
CONTAINER="aranya-reviewer-grant-browser"
WEB="http://127.0.0.1:3000/economy/administration"
API="http://127.0.0.1:8000/api/v1/reviewer-grants/requests"

def call(code):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",code],capture_output=True,text=True,check=True,timeout=30).stdout

def main():
    data=json.loads(call("from pathlib import Path; p=Path('/tmp/aranya-reviewer-grant-browser.json'); print(p.read_text()); p.unlink()"))
    checks=0;api_checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ca=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        cb=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        a,b=ca.new_page(),cb.new_page()
        methods=[]
        for page in (a,b):
            page.on("request",lambda req:methods.append(req.method) if "/api/v1/reviewer-grants/" in req.url else None)
            page.goto(WEB)
        def panel(page):return page.get_by_role("region",name="Reviewer grant administration")
        def grant(page,action,state,task):
            return panel(page).get_by_role("button",name=action+" · "+state,exact=False).filter(has_text="Task: "+task)
        def connect(page,key,ok=True):
            region=panel(page)
            region.get_by_label("Reviewer grant access token").fill(key)
            region.get_by_role("button",name="Connect reviewer grants").click()
            if ok:expect(region.get_by_role("button",name="Refresh reviewer grants")).to_be_enabled()
            else:expect(region.get_by_text("Reviewer grant access denied. Records cleared.")).to_be_visible()
        def refresh(page):
            region=panel(page)
            with page.expect_response(lambda r:r.url==API and r.request.method=="GET") as event:
                region.get_by_role("button",name="Refresh reviewer grants").click()
            assert event.value.status==200
            expect(region.get_by_role("button",name="Refresh reviewer grants")).to_be_enabled()
        def post(path,body,token,status):
            nonlocal api_checks
            resp=a.request.post(API+path,data=body,headers={"Authorization":"Bearer "+token})
            assert resp.status==status,(path,resp.status)
            api_checks+=1
            return resp.json()
        connect(a,data["stale"],False);checks+=1
        connect(a,data["foreign"],False);checks+=1
        connect(a,data["a"]);connect(b,data["b"]);checks+=2
        # A separate task already has genuine committed documentary history.
        for page in (a,b):
            grant(page,"REVOKE","EXECUTED",data["history_task"]).click()
            panel(page).get_by_role("button",name="Load documentary history").click()
            hist=panel(page).get_by_role("region",name="Documentary grant history")
            for label in ("Documentary receipts: 1","Exact structural bindings: 1","Unlinked receipts: 0",
                          "Inconsistent bindings: 0","Linked current grant inactive: 1","Linked newer current version: 1"):
                expect(hist.get_by_text(label,exact=True)).to_be_visible();checks+=1
            expect(hist.get_by_text("Structural reconciliation only.",exact=False)).to_be_visible();checks+=1
            expect(grant(page,"REVOKE","EXECUTED",data["task"])).to_have_count(0);checks+=1
        for action,previous,next_version in (("ISSUE",0,1),("REVOKE",1,2)):
            result=post("",dict(task_id=data["task"],reviewer_id=data["reviewer"],authority_ref=data["ref"],action=action),data["a"],201)
            rid=result["id"];d=dict(request_digest=result["request_digest"])
            refresh(a);refresh(b)
            for page in (a,b):
                expect(grant(page,action,"PENDING",data["task"])).to_be_visible();checks+=1
            post("/"+rid+"/approval",d,data["a"],403)
            post("/"+rid+"/approval",d,data["b"],201)
            refresh(a);refresh(b)
            for page in (a,b):
                expect(grant(page,action,"APPROVED",data["task"])).to_be_visible();checks+=1
            post("/"+rid+"/execute",d,data["b"],403)
            assert post("/"+rid+"/execute",d,data["a"],200)["version"]==next_version
            refresh(a);refresh(b)
            for page in (a,b):
                region=panel(page)
                grant(page,action,"EXECUTED",data["task"]).click()
                expect(region.get_by_text("Grant version: "+str(previous)+" → "+str(next_version))).to_be_visible();checks+=1
                expect(region.get_by_text("Request digest: "+d["request_digest"],exact=True)).to_be_visible();checks+=1
                expect(region.get_by_role("button",name="Approve independently")).to_have_count(0);checks+=1
            call("from app.commercial_review_grant_browser_lab import state; state("+str(action=="ISSUE")+","+str(next_version)+")")
        # The other task has executed grants but no documentary reviews.
        # Its empty history must not disclose the populated task.
        for page in (a,b):
            region=panel(page)
            with page.expect_response(lambda r:"/reviewer-grants/history/" in r.url and r.request.method=="GET") as event:
                region.get_by_role("button",name="Load documentary history").click()
            assert event.value.status==200;checks+=1
            hist=region.get_by_role("region",name="Documentary grant history")
            expect(hist.get_by_text("Documentary receipts: 0")).to_be_visible();checks+=1
            expect(hist.get_by_text("Structural reconciliation only.",exact=False)).to_be_visible();checks+=1
        call("from app.commercial_review_grant_browser_lab import authority; authority(False)")
        panel(b).get_by_role("button",name="Load documentary history").click()
        expect(panel(b).get_by_text("Reviewer grant access denied. Records cleared.")).to_be_visible();checks+=1
        expect(panel(b).get_by_role("region",name="Documentary grant history")).to_have_count(0);checks+=1
        connect(b,data["b"])
        refresh(b)
        expect(grant(b,"REVOKE","EXECUTED",data["task"])).to_have_count(0);checks+=1
        expect(grant(b,"REVOKE","EXECUTED",data["history_task"])).to_be_visible();checks+=1
        expect(panel(b).get_by_role("region",name="Selected reviewer grant")).to_have_count(0);checks+=1
        refresh(a)
        expect(grant(a,"REVOKE","EXECUTED",data["task"])).to_be_visible();checks+=1
        for page in (a,b):
            assert page.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");checks+=1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        assert set(methods)<= {"GET","OPTIONS"} and "GET" in methods;checks+=1
        ca.close();cb.close();browser.close()
    print(json.dumps({"reviewer_grant_live_browser_read_checks":checks,"explicit_http_mutation_checks":api_checks,"intercepted_api":False,"production_authorized":False}))
if __name__=="__main__":main()
