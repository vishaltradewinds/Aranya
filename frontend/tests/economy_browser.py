"""Native browser acceptance for existing synthetic commercial actors.

Run after commercial native probes so fixture counts remain unchanged.
Never emit access tokens, traces, captured screenshots or response bodies.
"""
import base64
import hashlib
import json
import re
import subprocess
from playwright.sync_api import sync_playwright, expect

WEB="http://127.0.0.1:3000/economy"
API="http://127.0.0.1:8000"
PHOTO=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWZkAAAAASUVORK5CYII=")

def lab_python(script,*args):
    return subprocess.run(["docker","compose","-f","compose.lab.yml","exec","-T","api",
        "python","-c",script,*args],capture_output=True,text=True,check=True,timeout=30).stdout

GUARD="""
from app.db import engine,RUNTIME
from app.db_security_probe import identity,require
from sqlalchemy import text
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Disposable lab required')
"""
def tokens():
    result=lab_python(GUARD+"""
import json
from app.auth import Principal,Role,issue_token
actors={'owner':('commercial-native-owner','commercial-native-a'),
        'foreign':('commercial-native-foreign','commercial-native-b')}
with engine.connect() as c:
    identity(c)
    for user,org in actors.values():
        require(c.execute(text("SELECT 1 FROM users WHERE id=:u AND organization_id=:o AND role='PRODUCER' AND active=true"),
            {'u':user,'o':org}).first(),'Fixture actor missing')
print(json.dumps({name:issue_token(Principal(user,org,Role.PRODUCER),expires_minutes=10) for name,(user,org) in actors.items()}))
""")
    result=json.loads(result)
    require(set(result)=={"owner","foreign"},"Wrong fixture tokens")
    return result

def require(ok,message):
    if not ok:raise RuntimeError(message)

def set_owner_active(active):
    lab_python(GUARD+"""
import sys
with engine.begin() as c:
    identity(c)
    require(c.execute(text("UPDATE users SET active=:a WHERE id='commercial-native-owner' AND organization_id='commercial-native-a'"),
        {'a':sys.argv[1]=='true'}).rowcount==1,'Wrong fixture update')
""","true" if active else "false")

def committed(journey,task,evidence):
    result=lab_python(GUARD+"""
import sys,json,hashlib
j,t,e=sys.argv[1:]
with engine.connect() as c:
    identity(c)
    row=c.execute(text('''SELECT j.state AS journey_state,s.owner_id,s.organization_id,t.state AS task_state,
        v.evidence_type,v.content_hash,v.payload,r.storage_status,r.entity_id
        FROM journeys j JOIN commercial_journey_scope s ON s.journey_id=j.id
        JOIN work_tasks t ON t.journey_id=j.id
        JOIN commercial_task_evidence v ON v.task_id=t.id
        JOIN evidence_objects r ON r.id=v.evidence_id
        WHERE j.id=:j AND t.id=:t AND v.evidence_id=:e'''),{'j':j,'t':t,'e':e}).mappings().one()
    print(json.dumps({'scoped':row['owner_id']=='commercial-native-owner' and row['organization_id']=='commercial-native-a',
        'journey':row['journey_state'],'task':row['task_state'],'type':row['evidence_type'],
        'hash':row['content_hash'],'bytes_hash':hashlib.sha256(row['payload']).hexdigest(),
        'stored':row['storage_status']=='DB_STORED' and row['entity_id']==t,
        'settlements':c.execute(text("SELECT count(*) FROM settlements WHERE task_id=:t"),{'t':t}).scalar_one()}))
""",journey,task,evidence)
    return json.loads(result)

def connect(page,token):
    page.get_by_label("Commercial access token").fill(token)
    page.get_by_role("button",name="Connect",exact=True).click()
    expect(page.locator('main[data-economy-session="connected"]')).to_be_visible()

def disconnected(page):
    expect(page.locator('main[data-economy-session="disconnected"]')).to_be_visible()
    expect(page.get_by_label("Commercial access token")).to_have_value("")
    expect(page.get_by_label("Existing journey identifier")).to_have_count(0)
    expect(page.get_by_label("Task photo")).to_have_count(0)

def main():
    auth=tokens()
    checks=0
    stage="startup"
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
        page=context.new_page()
        requests=[]
        page.on("request",lambda r:requests.append((r.method,r.url)) if r.url.startswith(API+"/api/v1/") else None)
        try:
            page.goto(WEB,wait_until="load")
            disconnected(page)
            require(not requests,"Unauthenticated API request");checks+=1
            stage="invalid token"
            page.get_by_label("Commercial access token").fill("invalid")
            page.get_by_role("button",name="Connect",exact=True).click()
            expect(page.get_by_text("Connection denied or unavailable.",exact=False)).to_be_visible()
            disconnected(page);checks+=1
            stage="owner access"
            connect(page,auth["owner"]);checks+=1
            page.get_by_role("button",name="Mere paas hai",exact=False).click()
            page.get_by_label("Tell ARANYA what you need").fill("I have 2 kg bamboo")
            with page.expect_response(lambda r:r.url==API+"/api/v1/ai/understand" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Ask ARANYA",exact=True).click()
            require(response.value.status==200,"AI request failed")
            expect(page.get_by_text("Advisory only",exact=True)).to_be_visible()
            require(not any(m=="POST" and u.endswith("/journeys") for m,u in requests),"AI created journey");checks+=2
            stage="journey creation"
            with page.expect_response(lambda r:r.url==API+"/api/v1/journeys" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Create journey",exact=True).click()
            require(response.value.status==201,"Journey creation failed")
            journey=response.value.json()["id"]
            require(re.fullmatch(r"ARJ-[A-F0-9]{12}",journey),"Invalid journey identifier")
            expect(page.get_by_text(journey,exact=True)).to_be_visible()
            page.get_by_role("button",name="Confirm intent",exact=True).click()
            expect(page.get_by_label("Task title")).to_be_visible();checks+=2
            stage="task creation and transitions"
            page.get_by_label("Task title").fill("Synthetic browser task")
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Create photo-evidence task").click()
            require(response.value.status==201,"Task creation failed")
            task=response.value.json()["id"]
            require(re.fullmatch(r"ART-[A-F0-9]{12}",task),"Invalid task identifier")
            page.get_by_role("button",name="Accept work",exact=True).click()
            expect(page.get_by_role("button",name="Start work",exact=True)).to_be_enabled()
            page.get_by_role("button",name="Start work",exact=True).click()
            expect(page.get_by_label("Task photo",exact=True)).to_be_visible();checks+=3
            stage="exact task capture"
            page.get_by_label("Task photo",exact=True).set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":PHOTO})
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks/"+task+"/evidence?evidence_type=PHOTO") as response:
                page.get_by_role("button",name="Upload to this task",exact=True).click()
            require(response.value.status==201,"Evidence upload failed")
            evidence=response.value.json()["id"]
            expect(page.get_by_text("Stored evidence: "+evidence,exact=False)).to_be_visible()
            sha=hashlib.sha256(PHOTO).hexdigest()
            require(committed(journey,task,evidence)=={"scoped":True,"journey":"INTENT_CONFIRMED","task":"IN_PROGRESS",
                "type":"PHOTO","hash":sha,"bytes_hash":sha,"stored":True,"settlements":0},"Committed evidence mismatch");checks+=2
            require(not any("/evidence-objects" in u for _,u in requests),"Placeholder evidence request");checks+=1
            stage="disconnect and foreign isolation"
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page)
            require(page.evaluate("() => localStorage.length === 0 && sessionStorage.length === 0"),"Browser credential or draft storage");checks+=2
            connect(page,auth["foreign"])
            page.get_by_label("Existing journey identifier").fill(journey)
            page.get_by_role("button",name="Open journey",exact=True).click()
            expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
            expect(page.get_by_label("Task title")).to_have_count(0)
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page);checks+=2
            stage="current identity revocation"
            connect(page,auth["owner"])
            set_owner_active(False)
            try:
                page.get_by_label("Existing journey identifier").fill(journey)
                page.get_by_role("button",name="Open journey",exact=True).click()
                disconnected(page);checks+=1
            finally:set_owner_active(True)
            stage="recover existing task"
            connect(page,auth["owner"])
            page.get_by_label("Existing journey identifier").fill(journey)
            page.get_by_role("button",name="Open journey",exact=True).click()
            expect(page.get_by_label("Existing task identifier")).to_be_visible()
            page.get_by_label("Existing task identifier").fill(task)
            page.get_by_role("button",name="Open task",exact=True).click()
            expect(page.get_by_label("Task photo",exact=True)).to_be_visible()
            page.reload(wait_until="load")
            disconnected(page);checks+=2
        except Exception:
            # Do not propagate Playwright diagnostics that may include form values.
            raise RuntimeError("Economy browser qualification failed at "+stage) from None
        finally:
            context.close();browser.close()
    print(json.dumps({"commercial_browser_checks":checks,"mobile_viewport":True,
        "committed_task_evidence":True,"current_identity_revocation":True,
        "production_sign_in":False,"production_authorized":False},sort_keys=True))

if __name__=="__main__":
    main()
