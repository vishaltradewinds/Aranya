"""Actual Chromium dual-administrator mutations, separate opt-in lab profile."""
import json
from reviewer_grant_live_browser import call,WEB,API
from playwright.sync_api import sync_playwright,expect
def main():
    d=json.loads(call("from pathlib import Path; p=Path('/tmp/aranya-reviewer-grant-browser.json'); print(p.read_text()); p.unlink()"))
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        ca=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        cb=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        a,b=ca.new_page(),cb.new_page()
        posts=[]
        def record(req):
            if req.method=="POST" and req.url.startswith(API):posts.append(req.url)
        for page,key in ((a,d["a"]),(b,d["b"])):
            page.on("request",record);page.goto(WEB)
            panel=page.get_by_role("region",name="Reviewer grant administration")
            panel.get_by_label("Reviewer grant access token").fill(key)
            panel.get_by_role("button",name="Connect reviewer grants").click()
            expect(panel.get_by_text("GOVERNED GRANT QUALIFICATION",exact=False)).to_be_visible();checks+=1
        pa=a.get_by_role("region",name="Reviewer grant administration")
        pb=b.get_by_role("region",name="Reviewer grant administration")
        expect(pb.get_by_role("region",name="Create reviewer grant")).to_have_count(0);checks+=1
        def refresh(panel):
            panel.get_by_role("button",name="Refresh reviewer grants").click()
            expect(panel.get_by_role("button",name="Refresh reviewer grants")).to_be_enabled()
        def select(panel,action,state):
            panel.get_by_role("button",name=action+" · "+state,exact=False).click()
            return panel.get_by_role("region",name="Selected reviewer grant")
        for action,old,new in (("ISSUE",0,1),("REVOKE",1,2)):
            create=pa.get_by_role("region",name="Create reviewer grant")
            create.get_by_label("Grant authority").select_option(label=action+" · "+d["task"]+" · "+d["reviewer"])
            expect(create.get_by_role("button",name="Create grant request")).to_be_disabled();checks+=1
            create.get_by_role("checkbox").check()
            create.get_by_role("button",name="Create grant request").click()
            expect(pa.get_by_role("button",name=action+" · PENDING",exact=False)).to_be_visible();checks+=1
            row=select(pa,action,"PENDING")
            expect(row.get_by_role("button",name="Approve reviewer grant")).to_be_disabled();checks+=1
            refresh(pb)
            row=select(pb,action,"PENDING")
            expect(row.get_by_role("button",name="Approve reviewer grant")).to_be_disabled();checks+=1
            row.get_by_role("checkbox").check()
            row.get_by_role("button",name="Approve reviewer grant").click()
            expect(pb.get_by_role("button",name=action+" · APPROVED",exact=False)).to_be_visible();checks+=1
            row=select(pb,action,"APPROVED")
            expect(row.get_by_role("button",name="Execute reviewer grant")).to_be_disabled();checks+=1
            refresh(pa)
            row=select(pa,action,"APPROVED")
            expect(row.get_by_role("button",name="Execute reviewer grant")).to_be_disabled();checks+=1
            row.get_by_role("checkbox").check()
            row.get_by_role("button",name="Execute reviewer grant").click()
            expect(pa.get_by_text("Grant version: "+str(old)+" → "+str(new))).to_be_visible();checks+=1
            call("from app.commercial_review_grant_browser_lab import state; state("+str(action=="ISSUE")+","+str(new)+")");checks+=1
        assert len(posts)==6 and sum(x.endswith("/approval") for x in posts)==2 and sum(x.endswith("/execute") for x in posts)==2;checks+=1
        for page in (a,b):
            assert page.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");checks+=1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
        ca.close();cb.close();browser.close()
    print(json.dumps({"governed_reviewer_grant_live_browser_checks":checks,"actual_browser_posts":len(posts),"intercepted_api":False,"production_authorized":False}))
if __name__=="__main__":main()
