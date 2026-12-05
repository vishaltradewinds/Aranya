"""Disposable native HTTP handover acceptance after the commercial read probes."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json
import httpx
from sqlalchemy import text
from .auth import Principal, Role, issue_token
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .commercial_task_evidence import canonical_digest

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM users WHERE id IN ('commercial-native-owner','commercial-native-receiver','commercial-native-foreign') AND active=true")==3,"Commercial fixture unavailable")
    tokens={actor:issue_token(Principal("commercial-native-"+actor,org,Role.PRODUCER),expires_minutes=10)
            for actor,org in (("owner","commercial-native-a"),("receiver","commercial-native-a"),("foreign","commercial-native-b"))}
    checks=0
    def request(actor,method,path,**kwargs):
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as client:
            return client.request(method,"http://127.0.0.1:8000/api/v1"+path,
                headers={"Authorization":"Bearer "+tokens[actor]},**kwargs)
    def call(actor,method,path,code,**kwargs):
        nonlocal checks
        response=request(actor,method,path,**kwargs)
        require(response.status_code==code,f"Handover {method} expected {code}, got {response.status_code}")
        checks+=1
        return response
    j=call("owner","POST","/journeys",201,json={"message":"I have 2 kg bamboo"}).json()["id"]
    call("owner","POST","/journeys/"+j+"/advance",200,json={"state":"INTENT_CONFIRMED","next_action":"ignored"})
    t=call("owner","POST","/work/tasks",201,json={"journey_id":j,"task_type":"SERVICE",
        "title":"Synthetic handover","evidence_required":["PHOTO","DOCUMENT"]}).json()["id"]
    path="/work/tasks/"+t
    for state in ("ACCEPTED","IN_PROGRESS"):
        call("owner","POST",path+"/state",200,json={"state":state})
    ids=[]
    for kind,payload in (("PHOTO",b"synthetic photo"),("DOCUMENT",b"synthetic document"),("NOTE",b"not shared")):
        ids.append(call("owner","POST",path+"/evidence",201,params={"evidence_type":kind},
            files={"file":("fixture.bin",payload,"application/octet-stream")}).json()["id"])
    propose="/transactions/tasks/"+t+"/handover"
    call("owner","POST",propose,409,json={"to_party":"commercial-native-receiver","evidence_ids":[ids[0]]})
    h=call("owner","POST",propose,201,json={"to_party":"commercial-native-receiver","evidence_ids":ids[:2],
        "quantity":2,"unit":"kg","notes":"synthetic terms"}).json()
    hid=h["id"];base="/transactions/handovers/"+hid
    packet=call("receiver","GET",base+"/packet",200).json()
    digest=packet["packet_digest"]
    require(digest==h["packet_digest"]==canonical_digest(packet["packet"]),"Packet digest mismatch")
    call("foreign","GET",base+"/packet",404)
    call("owner","GET",base+"/packet",404)
    require(call("receiver","GET",base+"/packet/evidence/"+ids[1],200).content==b"synthetic document","Evidence bytes mismatch")
    call("receiver","GET",base+"/packet/evidence/"+ids[2],404)
    call("receiver","POST",base+"/accept",409,json={"expected_digest":"0"*64})
    call("foreign","POST",base+"/accept",404,json={"expected_digest":digest})
    barrier=Barrier(2,timeout=5)
    def submit():
        barrier.wait()
        return request("receiver","POST",base+"/accept",json={"expected_digest":digest,"notes":"received"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(submit) for _ in range(2)]
        responses=[f.result(timeout=25) for f in futures]
    require(sorted(r.status_code for r in responses)==[200,409],"Acknowledgement did not commit exactly once")
    call("receiver","POST",base+"/accept",409,json={"expected_digest":digest})
    require(call("owner","GET",path,200).json()["state"]=="EVIDENCE_PENDING","Receipt exceeded authority")
    with engine.begin() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM commercial_handover_acknowledgements WHERE handover_id=:h AND packet_digest=:d",{"h":hid,"d":digest})==1,"Receipt missing")
        for table in ("commercial_handover_packets","commercial_handover_acknowledgements"):
            expect_sqlstate(c,f"UPDATE public.{table} SET packet_digest=packet_digest","23514")
            expect_sqlstate(c,f"DELETE FROM public.{table}","23514")
        expect_sqlstate(c,"TRUNCATE public.commercial_handover_acknowledgements","23514")
        expect_sqlstate(c,"TRUNCATE public.commercial_handover_packets,public.commercial_handover_acknowledgements","23514")
    print(json.dumps({"handover_http_checks":checks+2,"concurrent_acceptance_statuses":[200,409],
        "immutable_sql_denials":6,"production_authorized":False},sort_keys=True))
if __name__=="__main__":
    main()
