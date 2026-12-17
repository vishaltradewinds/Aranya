"""Live Chromium exact-object operational mutation acceptance (no interception)."""
import hashlib,json,subprocess,time
from playwright.sync_api import sync_playwright,expect

CONTAINER="aranya-epoch-mutation-browser"
ROOT="/tmp/aranya-epoch-mutation-browser"
WEB="http://127.0.0.1:3000/economy"
API="http://127.0.0.1:8000"
def command(script):
    return subprocess.run(["docker","exec",CONTAINER,"python","-c",script],capture_output=True,text=True,timeout=10)
def fixture(operation):
    path=ROOT+"/"+operation+".json"
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        result=command("from pathlib import Path; p=Path("+repr(path)+"); print(p.read_text()); p.unlink()")
        if result.returncode==0:return json.loads(result.stdout)
        time.sleep(.5)
    raise RuntimeError("Browser fixture unavailable: "+operation)
def main():
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        for op in ("transition","review","handover"):
            f=fixture(op)
            context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True,service_workers="block")
            page=context.new_page()
            posts=[]
            page.on("request",lambda req:posts.append(req.url) if req.method=="POST" and "/api/v1/" in req.url else None)
            page.goto(WEB)
            def login(token,ok):
                page.get_by_label("Commercial access token").fill(token)
                page.get_by_role("button",name="Connect",exact=True).click()
                if ok:expect(page.get_by_text("SCOPED EPOCH QUALIFICATION SESSION")).to_be_visible()
                else:expect(page.get_by_role("status")).to_contain_text("Connection denied")
            login(f["stale"],False);checks+=1
            login(f["token"],True);checks+=1
            def open_task(j,t):
                page.get_by_label("Existing journey identifier").fill(j)
                page.get_by_role("button",name="Open journey").click()
                expect(page.get_by_role("button",name="Find journey tasks")).to_be_visible()
                page.get_by_label("Existing task identifier").fill(t)
                page.get_by_role("button",name="Open task").click()
                expect(page.get_by_role("button",name="Recover saved task records")).to_be_visible()
            def inspect_review(t,o):
                page.get_by_label("Review task identifier").fill(t)
                page.get_by_label("Review outcome identifier").fill(o)
                with page.expect_response(lambda r:r.url.endswith("/outcomes/"+o+"/review") and r.request.method=="GET") as event:
                    page.get_by_role("button",name="Inspect submitted outcome").click()
                assert event.value.status==200
                return event.value.json()
            def inspect_handover(o):
                page.get_by_label("Handover identifier").fill(o)
                with page.expect_response(lambda r:r.url.endswith("/handovers/"+o+"/packet") and r.request.method=="GET") as event:
                    page.get_by_role("button",name="Inspect handover packet").click()
                assert event.value.status==200
                return event.value.json()
            def download(items,button):
                for item in items:
                    # Each evidence span's parent contains exactly its own button.
                    target=page.get_by_text(item["type"]+" · "+item["id"]+" · "+str(item["bytes"])+" bytes · SHA-256 "+item["sha256"],exact=True).locator("..").get_by_role("button",name=button,exact=True)
                    with page.expect_download() as event:target.click()
                    d=event.value
                    payload=d.path().read_bytes()
                    assert len(payload)==item["bytes"] and hashlib.sha256(payload).hexdigest()==item["sha256"]
                    d.delete()
            if op=="transition":
                page.get_by_label("Tell ARANYA what you need").fill("Synthetic")
                expect(page.get_by_role("button",name="Create journey")).to_be_disabled();checks+=1
                open_task(f["other_journey_id"],f["other_id"])
                expect(page.get_by_role("button",name="Accept work")).to_be_disabled();checks+=1
                open_task(f["journey_id"],f["object_id"])
                expect(page.get_by_role("button",name="Accept work")).to_be_enabled();checks+=1
                endpoint="/api/v1/work/tasks/"+f["object_id"]+"/state"
                with page.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=="POST") as event:
                    page.get_by_role("button",name="Accept work").click()
                assert event.value.status==200 and event.value.json()["state"]=="ACCEPTED";checks+=1
                expect(page.get_by_role("button",name="Start work")).to_be_visible();checks+=1
            elif op=="review":
                packet=inspect_review(f["other_task_id"],f["other_id"])
                expect(page.get_by_role("button",name="Record documentary review")).to_be_disabled();checks+=1
                packet=inspect_review(f["task_id"],f["object_id"])
                assert packet["expected_digest"]==f["digest"];checks+=1
                expect(page.get_by_role("button",name="Record documentary review")).to_be_disabled();checks+=1
                download(packet["manifest"]["items"],"Verify bytes and download");checks+=1
                page.get_by_label("Documentary review note").fill("Synthetic scoped review")
                page.get_by_role("checkbox",name="I examined every submitted evidence object",exact=False).check()
                expect(page.get_by_role("button",name="Record documentary review")).to_be_enabled();checks+=1
                endpoint="/api/v1/work/tasks/"+f["task_id"]+"/outcomes/"+f["object_id"]+"/review"
                with page.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=="POST") as event:
                    page.get_by_role("button",name="Record documentary review").click()
                assert event.value.status==201;checks+=1
                expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_be_visible();checks+=1
            else:
                page.get_by_role("button",name="Receive handover").click()
                inspect_handover(f["other_id"])
                expect(page.get_by_role("button",name="Acknowledge exact handover")).to_be_disabled();checks+=1
                packet=inspect_handover(f["object_id"])
                assert packet["packet_digest"]==f["digest"];checks+=1
                expect(page.get_by_role("button",name="Acknowledge exact handover")).to_be_disabled();checks+=1
                download(packet["packet"]["evidence"]["items"],"Verify and download handover evidence");checks+=1
                page.get_by_label("Handover acknowledgement note").fill("Synthetic scoped acknowledgement")
                page.get_by_role("checkbox",name="I examined the exact terms",exact=False).check()
                expect(page.get_by_role("button",name="Acknowledge exact handover")).to_be_enabled();checks+=1
                endpoint="/api/v1/transactions/handovers/"+f["object_id"]+"/accept"
                with page.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=="POST") as event:
                    page.get_by_role("button",name="Acknowledge exact handover").click()
                assert event.value.status==200;checks+=1
                expect(page.get_by_text("Handover receipt recorded",exact=True)).to_be_visible();checks+=1
            assert len(posts)==1 and posts[0].endswith(endpoint);checks+=1
            assert page.evaluate("!Object.values({...localStorage,...sessionStorage}).some(v=>v.includes('eyJ'))");checks+=1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth");checks+=1
            context.close()
            result=command("from pathlib import Path; Path("+repr(ROOT+"/"+op+".done")+").touch(exist_ok=False)")
            assert result.returncode==0
        browser.close()
    print(json.dumps({"epoch_scoped_live_browser_checks":checks,"intercepted_api":False,"production_authorized":False}))
if __name__=="__main__":
    main()
