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
actors={'owner':('commercial-native-owner','commercial-native-a',Role.PRODUCER),
        'foreign':('commercial-native-foreign','commercial-native-b',Role.PRODUCER),
        'receiver':('commercial-native-receiver','commercial-native-a',Role.PRODUCER),
        'reviewer':('commercial-native-reviewer','commercial-native-b',Role.COMPLIANCE),
        'same':('commercial-native-same','commercial-native-a',Role.COMPLIANCE)}
with engine.connect() as c:
    identity(c)
    for user,org,role in actors.values():
        require(c.execute(text("SELECT 1 FROM users WHERE id=:u AND organization_id=:o AND role=:r AND active=true"),
            {'u':user,'o':org,'r':role.value}).first(),'Fixture actor missing')
print(json.dumps({name:issue_token(Principal(user,org,role),expires_minutes=10) for name,(user,org,role) in actors.items()}))
""")
    result=json.loads(result)
    require(set(result)=={"owner","foreign","receiver","reviewer","same"},"Wrong fixture tokens")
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

def grant(task,actor,operation):
    lab_python(GUARD+"""
import sys
task,actor,operation=sys.argv[1:]
require(actor in ('reviewer','same') and operation in ('insert','revoke','restore'),'Wrong grant action')
user='commercial-native-'+actor
org='commercial-native-b' if actor=='reviewer' else 'commercial-native-a'
with engine.begin() as c:
    identity(c)
    if operation=='insert':
        result=c.execute(text("INSERT INTO commercial_task_review_grants(task_id,reviewer_id,reviewer_org_id,active,authority_ref) VALUES (:t,:u,:o,true,'synthetic browser assignment')"),{'t':task,'u':user,'o':org})
    else:
        result=c.execute(text("UPDATE commercial_task_review_grants SET active=:a WHERE task_id=:t AND reviewer_id=:u AND reviewer_org_id=:o"),{'a':operation=='restore','t':task,'u':user,'o':org})
    require(result.rowcount==1,'Wrong fixture grant')
""",task,actor,operation)

def committed_review(task,outcome,evidence,digest,manifest_digest):
    result=lab_python(GUARD+"""
import sys,json
from app.commercial_task_evidence import canonical_digest
t,o,e,d,m=sys.argv[1:]
with engine.connect() as c:
    identity(c)
    r=c.execute(text('''SELECT r.task_id,r.evidence_id,r.outcome_digest,r.reviewer_id,r.reviewer_org_id,r.note,
        r.authority_ref,o.state,t.state AS task_state,m.manifest,m.manifest_digest
        FROM commercial_outcome_reviews r JOIN work_outcomes o ON o.id=r.outcome_id
        JOIN work_tasks t ON t.id=r.task_id JOIN commercial_outcome_manifests m ON m.outcome_id=o.id
        WHERE r.outcome_id=:o'''),{'o':o}).mappings().one()
    result=(r['task_id']==t and r['evidence_id']==e and r['outcome_digest']==d
        and r['reviewer_id']=='commercial-native-reviewer' and r['reviewer_org_id']=='commercial-native-b'
        and r['note']=='Synthetic browser documentary review' and r['authority_ref']=='synthetic browser assignment'
        and r['state']=='DOCUMENTED' and r['task_state']=='EVIDENCE_PENDING'
        and canonical_digest(r['manifest'])==r['manifest_digest']==m
        and len(r['manifest']['items'])==1 and r['manifest']['items'][0]['id']==e
        and c.execute(text("SELECT count(*) FROM settlements WHERE task_id=:t"),{'t':t}).scalar_one()==0)
    print(json.dumps(result))
""",task,outcome,evidence,digest,manifest_digest)
    require(json.loads(result) is True,"Committed review mismatch")

def review_ids(page,task,outcome):
    page.get_by_label("Review task identifier").fill(task)
    page.get_by_label("Review outcome identifier").fill(outcome)

def inspect_review(page,task,outcome):
    path=API+"/api/v1/work/tasks/"+task+"/outcomes/"+outcome+"/review"
    with page.expect_response(lambda r:r.url==path and r.request.method=="GET") as response:
        page.get_by_role("button",name="Inspect submitted outcome",exact=True).click()
    require(response.value.status==200,"Review inspection denied")
    data=response.value.json()
    expect(page.get_by_text("Exact claim digest: "+data["expected_digest"],exact=True)).to_be_visible()
    return data

def download_review(page,evidence):
    with page.expect_download() as event:
        page.get_by_role("button",name="Verify bytes and download",exact=True).click()
    download=event.value
    require(download.suggested_filename==evidence+".bin","Unexpected evidence filename")
    require(download.path().read_bytes()==PHOTO,"Downloaded evidence changed")
    download.delete()
    expect(page.get_by_role("button",name="Download again",exact=True)).to_be_visible()

def fill_review(page):
    page.get_by_label("Documentary review note").fill("Synthetic browser documentary review")
    page.get_by_role("checkbox",name="I examined every submitted evidence object",exact=False).check()
    expect(page.get_by_role("button",name="Record documentary review",exact=True)).to_be_enabled()

def committed_handover(task,handover,evidence,digest):
    result=lab_python(GUARD+"""
import sys,json
from app.commercial_task_evidence import canonical_digest
t,h,e,d=sys.argv[1:]
with engine.connect() as c:
    identity(c)
    r=c.execute(text('''SELECT h.state,h.accepted_by,h.accepted_at,h.quantity,h.unit,h.notes,
        t.state AS task_state,s.sender_id,s.recipient_id,s.organization_id,s.task_id,
        p.packet,p.packet_digest,a.packet_digest AS acknowledgement_digest,a.note,a.recipient_id AS acknowledged_by
        FROM handovers h JOIN work_tasks t ON t.id=h.task_id
        JOIN commercial_handover_scope s ON s.handover_id=h.id
        JOIN commercial_handover_packets p ON p.handover_id=h.id
        JOIN commercial_handover_acknowledgements a ON a.handover_id=h.id WHERE h.id=:h'''),{'h':h}).mappings().one()
    result=(r['task_id']==t and r['sender_id']=='commercial-native-owner'
        and r['recipient_id']==r['accepted_by']==r['acknowledged_by']=='commercial-native-receiver'
        and r['organization_id']=='commercial-native-a' and r['state']=='ACCEPTED' and r['accepted_at'] is not None
        and r['task_state']=='EVIDENCE_PENDING' and r['quantity']==2 and r['unit']=='kg'
        and r['notes']=='Synthetic browser proposal' and r['note']=='Synthetic browser acknowledgement'
        and canonical_digest(r['packet'])==r['packet_digest']==r['acknowledgement_digest']==d
        and len(r['packet']['evidence']['items'])==1 and r['packet']['evidence']['items'][0]['id']==e
        and c.execute(text("SELECT count(*) FROM settlements WHERE task_id=:t"),{'t':t}).scalar_one()==0)
    print(json.dumps(result))
""",task,handover,evidence,digest)
    require(json.loads(result) is True,"Committed handover mismatch")

def inspect_handover(page,handover):
    path=API+"/api/v1/transactions/handovers/"+handover+"/packet"
    with page.expect_response(lambda r:r.url==path and r.request.method=="GET") as response:
        page.get_by_role("button",name="Inspect handover packet",exact=True).click()
    require(response.value.status==200,"Handover inspection denied")
    packet=response.value.json()
    expect(page.get_by_text("Exact packet digest: "+packet["packet_digest"],exact=True)).to_be_visible()
    return packet

def download_handover(page,evidence):
    with page.expect_download() as event:
        page.get_by_role("button",name="Verify and download handover evidence",exact=True).click()
    download=event.value
    require(download.suggested_filename==evidence+".bin" and download.path().read_bytes()==PHOTO,"Handover bytes changed")
    download.delete()
    expect(page.get_by_role("button",name="Download handover evidence again",exact=True)).to_be_visible()

def confirm_handover(page):
    page.get_by_label("Handover acknowledgement note").fill("Synthetic browser acknowledgement")
    page.get_by_role("checkbox",name="I examined the exact terms",exact=False).check()
    expect(page.get_by_role("button",name="Acknowledge exact handover",exact=True)).to_be_enabled()

def recipient_mode(page,token,handover):
    connect(page,token)
    page.get_by_role("button",name="Receive handover",exact=True).click()
    page.get_by_label("Handover identifier").fill(handover)

def connect(page,token):
    page.get_by_label("Commercial access token").fill(token)
    page.get_by_role("button",name="Connect",exact=True).click()
    expect(page.locator('main[data-economy-session="connected"]')).to_be_visible()

def disconnected(page):
    expect(page.locator('main[data-economy-session="disconnected"]')).to_be_visible()
    expect(page.get_by_label("Commercial access token")).to_have_value("")
    expect(page.get_by_label("Existing journey identifier")).to_have_count(0)
    expect(page.get_by_label("Task photo")).to_have_count(0)
    expect(page.get_by_label("Review task identifier")).to_have_count(0)
    expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_have_count(0)
    expect(page.get_by_label("Handover identifier")).to_have_count(0)
    expect(page.get_by_text("Handover receipt recorded",exact=True)).to_have_count(0)

def discover_record(page,find,region,next_page,endpoint,field,record_id,*,present=True,state=None):
    """Navigate bounded discovery pages without entering a record identifier."""
    control=find
    seen=set()
    for _ in range(50):
        with page.expect_response(lambda r:r.url.startswith(API+endpoint+"?") and r.request.method=="GET") as event:
            page.get_by_role("button",name=control,exact=True).click()
        response=event.value
        require(response.status==200 and response.headers.get("cache-control")=="no-store","Discovery unavailable or cacheable")
        data=response.json()
        require(isinstance(data["items"],list) and len(data["items"])<=25,"Unbounded discovery page")
        panel=page.get_by_label(region,exact=True)
        expect(panel).to_be_visible()
        target=panel.get_by_role("button").filter(has_text=record_id)
        matches=[r for r in data["items"] if r[field]==record_id]
        require(len(matches)<=1,"Duplicate record")
        if matches:
            require(present,"Unauthorized record disclosed")
            if state is not None:require(matches[0]["state"]==state,"Unexpected discovered state")
            expect(target).to_have_count(1)
            expect(target).to_be_enabled()
            target.click()
            return
        expect(target).to_have_count(0)
        cursor=data["next_cursor"]
        if cursor is None:
            require(not present,"Expected record missing")
            return
        require(cursor not in seen,"Discovery pagination loop")
        seen.add(cursor)
        control=next_page
    raise RuntimeError("Discovery exceeds bounded fixture pages")

def find_journey(page,journey,*,present=True):
    discover_record(page,"Find my journeys","My journeys","Next journeys","/api/v1/journeys","id",journey,present=present)
    if present:expect(page.get_by_label("Existing journey identifier")).to_have_value(journey)

def find_task(page,task):
    discover_record(page,"Find journey tasks","Journey tasks","Next tasks","/api/v1/work/tasks","id",task)
    expect(page.get_by_label("Existing task identifier")).to_have_value(task)

def find_review(page,task,outcome,*,present=True,state=None):
    discover_record(page,"Find my review assignments","Review assignments","Next assignments",
        "/api/v1/work/review-assignments","outcome_id",outcome,present=present,state=state)
    expect(page.get_by_label("Review task identifier")).to_have_value(task if present else "")
    expect(page.get_by_label("Review outcome identifier")).to_have_value(outcome if present else "")

def find_handover(page,handover,*,present=True,state=None):
    discover_record(page,"Find my incoming handovers","Incoming handovers","Next handovers",
        "/api/v1/transactions/handovers","handover_id",handover,present=present,state=state)
    expect(page.get_by_label("Handover identifier")).to_have_value(handover if present else "")

def recover_task(page,task):
    with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks/"+task+"/recovery" and r.request.method=="GET") as event:
        page.get_by_role("button",name="Recover saved task records",exact=True).click()
    response=event.value
    require(response.status==200 and response.headers.get("cache-control")=="no-store","Task recovery unavailable")
    data=response.json()
    require(data["task_id"]==task and data["payable"] is False and data["physical_outcome_verified"] is False,"Unexpected recovery authority")
    expect(page.get_by_label("Recovered task records",exact=True)).to_be_visible()
    return data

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
            stage="discover and recover saved photo after disconnect"
            uploads=sum(m=="POST" and "/evidence?" in u for m,u in requests)
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page)
            connect(page,auth["owner"])
            find_journey(page,journey)
            find_task(page,task)
            saved=recover_task(page,task)
            require(saved["state"]=="IN_PROGRESS" and saved["outcome"] is None and saved["handover"] is None
                and saved["evidence"]==[{"id":evidence,"task_id":task,"evidence_type":"PHOTO","content_hash":sha,
                    "size_bytes":len(PHOTO),"storage_status":"DB_STORED"}],"Saved evidence not exact")
            page.get_by_role("button",name="Select saved photo",exact=True).click()
            expect(page.get_by_text("Stored evidence: "+evidence,exact=False)).to_be_visible()
            require(sum(m=="POST" and "/evidence?" in u for m,u in requests)==uploads,"Recovery reuploaded evidence");checks+=4
            stage="explicit outcome claim"
            page.get_by_label("Outcome claim note").fill("Synthetic browser service outcome")
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks/"+task+"/outcomes" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Submit outcome claim",exact=True).click()
            require(response.value.status==201,"Claim submission failed")
            claim=response.value.json()
            outcome=claim["id"];manifest_digest=claim["manifest_digest"]
            require(re.fullmatch(r"ARO-[A-F0-9]{12}",outcome) and claim["state"]=="CLAIMED" and re.fullmatch(r"[a-f0-9]{64}",manifest_digest),"Unexpected claim")
            expect(page.get_by_text("Outcome claimed: "+outcome,exact=True)).to_be_visible();checks+=2
            stage="disconnect and foreign isolation"
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page)
            require(page.evaluate("() => localStorage.length === 0 && sessionStorage.length === 0"),"Browser credential or draft storage");checks+=2
            connect(page,auth["foreign"])
            find_journey(page,journey,present=False);checks+=1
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
            stage="recover existing claim"
            connect(page,auth["owner"])
            find_journey(page,journey)
            find_task(page,task)
            recovered=recover_task(page,task)
            require(recovered["outcome"]=={"id":outcome,"task_id":task,"state":"CLAIMED","manifest_digest":manifest_digest},"Claim recovery mismatch")
            expect(page.get_by_label("Recovered task records").get_by_text("Outcome: "+outcome+" · CLAIMED",exact=True)).to_be_visible()
            expect(page.get_by_role("button",name="Submit outcome claim",exact=True)).to_have_count(0);checks+=2
            expect(page.get_by_label("Task photo",exact=True)).to_be_visible()
            page.reload(wait_until="load")
            disconnected(page);checks+=2
            stage="independent reviewer without grant"
            connect(page,auth["reviewer"])
            find_review(page,task,outcome,present=False);checks+=1
            review_ids(page,task,outcome)
            page.get_by_role("button",name="Inspect submitted outcome",exact=True).click()
            expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
            expect(page.get_by_role("button",name="Record documentary review",exact=True)).to_have_count(0);checks+=1
            stage="same organization reviewer denial"
            grant(task,"same","insert")
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            connect(page,auth["same"])
            find_review(page,task,outcome,present=False);checks+=1
            review_ids(page,task,outcome)
            page.get_by_role("button",name="Inspect submitted outcome",exact=True).click()
            expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible();checks+=1
            stage="independent authorized manifest"
            grant(task,"reviewer","insert")
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            connect(page,auth["reviewer"])
            find_review(page,task,outcome,state="CLAIMED");checks+=1
            packet=inspect_review(page,task,outcome)
            require(packet["manifest_digest"]==manifest_digest and packet["manifest"]["items"]==
                [{"id":evidence,"type":"PHOTO","sha256":sha,"bytes":len(PHOTO)}],"Manifest not exact");checks+=1
            expect(page.get_by_role("button",name="Record documentary review",exact=True)).to_be_disabled()
            expect(page.get_by_role("checkbox")).to_be_disabled();checks+=1
            download_review(page,evidence);checks+=1
            fill_review(page);checks+=1
            stage="revocation after evidence inspection"
            grant(task,"reviewer","revoke")
            try:
                page.get_by_role("button",name="Record documentary review",exact=True).click()
                expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
                expect(page.get_by_role("button",name="Record documentary review",exact=True)).to_have_count(0)
                expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_have_count(0);checks+=2
                find_review(page,task,outcome,present=False);checks+=1
            finally:grant(task,"reviewer","restore")
            stage="authorized documentary receipt"
            find_review(page,task,outcome,state="CLAIMED")
            packet=inspect_review(page,task,outcome)
            download_review(page,evidence)
            fill_review(page)
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks/"+task+"/outcomes/"+outcome+"/review" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Record documentary review",exact=True).click()
            require(response.value.status==201,"Review submission failed")
            reviewed=response.value.json()
            require(reviewed["state"]=="DOCUMENTED" and reviewed["outcome_digest"]==packet["expected_digest"]
                and reviewed["physical_outcome_verified"] is False and reviewed["payable"] is False,"Unexpected review authority")
            expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_be_visible()
            expect(page.get_by_text("Physical outcome not verified · Not payable",exact=True)).to_be_visible()
            committed_review(task,outcome,evidence,packet["expected_digest"],manifest_digest);checks+=3
            stage="historical receipt recovery and grant revocation"
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page)
            connect(page,auth["reviewer"])
            find_review(page,task,outcome,state="DOCUMENTED");checks+=1
            page.get_by_role("button",name="Recover documentary receipt",exact=True).click()
            expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_be_visible();checks+=1
            grant(task,"reviewer","revoke")
            try:
                page.get_by_role("button",name="Recover documentary receipt",exact=True).click()
                expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
                expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_have_count(0);checks+=1
                find_review(page,task,outcome,present=False);checks+=1
            finally:grant(task,"reviewer","restore")
            find_review(page,task,outcome,state="DOCUMENTED")
            page.get_by_role("button",name="Recover documentary receipt",exact=True).click()
            expect(page.get_by_text("Documentary receipt recorded",exact=True)).to_be_visible()
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page);checks+=2
            stage="handover proposal on separate task"
            connect(page,auth["owner"])
            page.get_by_label("Existing journey identifier").fill(journey)
            page.get_by_role("button",name="Open journey",exact=True).click()
            page.get_by_label("Task title").fill("Synthetic browser handover task")
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Create photo-evidence task").click()
            require(response.value.status==201,"Handover task creation failed")
            ht=response.value.json()["id"]
            page.get_by_role("button",name="Accept work",exact=True).click()
            page.get_by_role("button",name="Start work",exact=True).click()
            page.get_by_label("Task photo",exact=True).set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":PHOTO})
            with page.expect_response(lambda r:r.url==API+"/api/v1/work/tasks/"+ht+"/evidence?evidence_type=PHOTO") as response:
                page.get_by_role("button",name="Upload to this task",exact=True).click()
            require(response.value.status==201,"Handover photo upload failed")
            he=response.value.json()["id"]
            page.get_by_label("Handover recipient identifier").fill("commercial-native-owner")
            page.get_by_label("Handover quantity").fill("2")
            page.get_by_label("Handover unit").fill("kg")
            page.get_by_label("Handover proposal note").fill("Synthetic browser proposal")
            expect(page.get_by_role("button",name="Submit handover proposal",exact=True)).to_be_disabled();checks+=1
            page.get_by_label("Handover recipient identifier").fill("commercial-native-receiver")
            with page.expect_response(lambda r:r.url==API+"/api/v1/transactions/tasks/"+ht+"/handover" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Submit handover proposal",exact=True).click()
            require(response.value.status==201,"Handover proposal failed")
            proposal=response.value.json();hid=proposal["id"];hd=proposal["packet_digest"]
            require(proposal["state"]=="PENDING_ACCEPTANCE" and proposal["task_id"]==ht and re.fullmatch(r"[a-f0-9]{64}",hd),"Unexpected proposal")
            expect(page.get_by_text("Handover proposed: "+hid,exact=True)).to_be_visible();checks+=2
            stage="sender recovers proposed handover"
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page)
            connect(page,auth["owner"])
            find_journey(page,journey)
            find_task(page,ht)
            recovered=recover_task(page,ht)
            require(recovered["handover"]["id"]==hid and recovered["handover"]["packet_digest"]==hd and recovered["state"]=="HANDOVER_PENDING","Proposal recovery mismatch")
            expect(page.get_by_label("Recovered task records").get_by_text("Handover: "+hid+" · PENDING_ACCEPTANCE",exact=True)).to_be_visible()
            expect(page.get_by_role("button",name="Submit handover proposal",exact=True)).to_have_count(0);checks+=3
            stage="sender and foreign recipient denial"
            page.get_by_role("button",name="Receive handover",exact=True).click()
            find_handover(page,hid,present=False);checks+=1
            page.get_by_label("Handover identifier").fill(hid)
            page.get_by_role("button",name="Inspect handover packet",exact=True).click()
            expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page);checks+=1
            recipient_mode(page,auth["foreign"],hid)
            find_handover(page,hid,present=False);checks+=1
            page.get_by_label("Handover identifier").fill(hid)
            page.get_by_role("button",name="Inspect handover packet",exact=True).click()
            expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
            page.get_by_role("button",name="Disconnect and clear workspace").click();checks+=1
            stage="authorized handover inspection"
            connect(page,auth["receiver"])
            page.get_by_role("button",name="Receive handover",exact=True).click()
            find_handover(page,hid,state="PENDING_ACCEPTANCE");checks+=1
            packet=inspect_handover(page,hid)
            require(packet["packet_digest"]==hd and packet["packet"]["quantity"]==2 and packet["packet"]["unit"]=="kg"
                and packet["packet"]["evidence"]["items"]==[{"id":he,"type":"PHOTO","sha256":sha,"bytes":len(PHOTO)}],"Handover packet mismatch")
            expect(page.get_by_role("button",name="Acknowledge exact handover",exact=True)).to_be_disabled()
            expect(page.get_by_role("checkbox")).to_be_disabled();checks+=2
            download_handover(page,he);confirm_handover(page);checks+=2
            stage="sender revoked after inspection"
            set_owner_active(False)
            try:
                page.get_by_role("button",name="Acknowledge exact handover",exact=True).click()
                expect(page.get_by_text("Request denied or unavailable (HTTP 404)",exact=True)).to_be_visible()
                expect(page.get_by_role("button",name="Acknowledge exact handover",exact=True)).to_have_count(0)
                expect(page.get_by_text("Handover receipt recorded",exact=True)).to_have_count(0);checks+=2
                find_handover(page,hid,present=False);checks+=1
            finally:set_owner_active(True)
            stage="exact handover acknowledgement"
            find_handover(page,hid,state="PENDING_ACCEPTANCE")
            inspect_handover(page,hid);download_handover(page,he);confirm_handover(page)
            with page.expect_response(lambda r:r.url==API+"/api/v1/transactions/handovers/"+hid+"/accept" and r.request.method=="POST") as response:
                page.get_by_role("button",name="Acknowledge exact handover",exact=True).click()
            require(response.value.status==200 and response.value.json()["state"]=="ACCEPTED","Handover acknowledgement failed")
            expect(page.get_by_text("Handover receipt recorded",exact=True)).to_be_visible()
            expect(page.get_by_text("Historical acknowledgement only · Not payable",exact=True)).to_be_visible()
            committed_handover(ht,hid,he,hd);checks+=3
            stage="historical receipt with sender revoked"
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            connect(page,auth["receiver"])
            page.get_by_role("button",name="Receive handover",exact=True).click()
            set_owner_active(False)
            try:
                find_handover(page,hid,state="ACCEPTED");checks+=1
                page.get_by_role("button",name="Recover handover receipt",exact=True).click()
                expect(page.get_by_text("Handover receipt recorded",exact=True)).to_be_visible();checks+=1
            finally:set_owner_active(True)
            page.get_by_role("button",name="Disconnect and clear workspace").click()
            disconnected(page);checks+=1
        except Exception:
            # Do not propagate Playwright diagnostics that may include form values.
            raise RuntimeError("Economy browser qualification failed at "+stage) from None
        finally:
            context.close();browser.close()
    print(json.dumps({"commercial_browser_checks":checks,"mobile_viewport":True,
        "committed_task_evidence":True,"current_identity_revocation":True,
        "independent_documentary_review":True,"review_grant_revocation":True,"historical_receipt_recovery":True,
        "handover_browser_receipt":True,"handover_sender_revocation":True,
        "owner_discovery_and_recovery":True,"review_assignment_discovery":True,"incoming_handover_discovery":True,
        "production_sign_in":False,"production_authorized":False},sort_keys=True))

if __name__=="__main__":
    main()
