"""Native synthetic source-event acceptance, not a production replay ledger.

The fixture signs measurement bytes before HTTP upload, then the trusted lab
relying party pins the committed packet and source policy. Disposable tables
record an exact event once. No real device, independent key custody or API
exposure. Business state remains unchanged by event acceptance.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
import base64
import hashlib
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sqlalchemy import text
from .commercial_field_native_probe import run as measured_handover
from .commercial_measurement_source import CONTRACT,sign_measurement,evaluate_signed_mass
from .commercial_verify_worker import digest
from .commercial_verifier_snapshot import snapshot
from .db_security_probe import identity,require,scalar,expect_sqlstate

POLICY="public.aranya_probe_source_policy"
EVENT="public.aranya_probe_source_event"

def setup(owner,field,policy,event_id):
    packet=field["packet"];criterion=field["criterion"]
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regclass(:p) IS NULL AND to_regclass(:e) IS NULL",
            {"p":POLICY,"e":EVENT}),"Source probe objects already exist")
        c.exec_driver_sql(f"""CREATE TABLE {POLICY} (
          key_id text PRIMARY KEY, policy jsonb NOT NULL, policy_digest text NOT NULL,
          revoked boolean NOT NULL DEFAULT false)""")
        c.exec_driver_sql(f"""CREATE TABLE {EVENT} (
          event_id text PRIMARY KEY CHECK(length(event_id)=64),
          key_id text NOT NULL REFERENCES {POLICY}(key_id),
          evidence_id text NOT NULL UNIQUE REFERENCES public.commercial_task_evidence(evidence_id),
          handover_id text NOT NULL REFERENCES public.commercial_handover_acknowledgements(handover_id),
          criterion jsonb NOT NULL, criterion_digest text NOT NULL,
          policy_digest text NOT NULL, measurement_hash text NOT NULL,
          proof jsonb, assessment_digest text, recorded_at timestamptz,
          CHECK((proof IS NULL AND assessment_digest IS NULL AND recorded_at IS NULL)
             OR (proof IS NOT NULL AND assessment_digest IS NOT NULL AND recorded_at IS NOT NULL)))""")
        c.exec_driver_sql(f"REVOKE ALL ON {POLICY},{EVENT} FROM PUBLIC")
        c.execute(text(f"INSERT INTO {POLICY}(key_id,policy,policy_digest) VALUES (:key,CAST(:policy AS jsonb),:digest)"),
            {"key":policy["key_id"],"policy":json.dumps(policy),"digest":digest(policy)})
        c.execute(text(f"""INSERT INTO {EVENT}(event_id,key_id,evidence_id,handover_id,criterion,
          criterion_digest,policy_digest,measurement_hash)
          VALUES (:event,:key,:evidence,:handover,CAST(:criterion AS jsonb),:cd,:pd,:mh)"""),
            {"event":event_id,"key":policy["key_id"],"evidence":criterion["measurement_id"],
             "handover":packet["claim"]["id"],"criterion":json.dumps(criterion),
             "cd":field["expected_criteria_digest"],"pd":digest(policy),"mh":packet["evidence"][0]["content_hash"]})

def consume(c,event_id,proof,*,restricted=False):
    if restricted:
        from .schema_readiness import check_runtime_role
        check_runtime_role(c)
        require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==
            ("aranya_lab","aranya_probe_source_relying","aranya_probe_source_relying"),"Wrong relying-party identity")
    else:
        identity(c)
    e=c.execute(text(f"SELECT * FROM {EVENT} WHERE event_id=:e FOR UPDATE"),{"e":event_id}).mappings().one_or_none()
    if e is None or e["recorded_at"] is not None:
        raise ValueError("Source event unavailable")
    if restricted:
        c.execute(text("SELECT public.aranya_probe_lock_source_context(:e)"),{"e":event_id}).scalar_one()
    lock="" if restricted else " FOR SHARE"
    p=c.execute(text(f"SELECT * FROM {POLICY} WHERE key_id=:k"+lock),{"k":e["key_id"]}).mappings().one()
    if p["revoked"] or p["policy_digest"]!=e["policy_digest"]:
        raise ValueError("Source policy unavailable")
    # Lock mutable task, claim and registry records in the same transaction
    # before exporting. Immutable evidence, packet and receipt are read as-is.
    if not restricted:
        require(c.execute(text("""SELECT t.id FROM public.work_tasks t JOIN public.handovers h ON h.task_id=t.id
            WHERE h.id=:h FOR UPDATE OF t,h"""),{"h":e["handover_id"]}).scalar_one() is not None,"Missing task")
        c.execute(text("SELECT id FROM public.evidence_objects WHERE id=:e FOR SHARE"),{"e":e["evidence_id"]}).scalar_one()
    packet=snapshot(c,"handover",e["handover_id"],read_schema="aranya_probe_source_read" if restricted else "public")
    if len(packet["evidence"])!=1 or packet["evidence"][0]["content_hash"]!=e["measurement_hash"]:
        raise ValueError("Source evidence changed")
    # Fixed synthetic clock: fixture observation at 150. Not a trusted real capture timestamp.
    report=evaluate_signed_mass(packet,e["criterion"],proof,p["policy"],
        expected_criteria_digest=e["criterion_digest"],expected_policy_digest=e["policy_digest"],
        expected_event_id=event_id,now=175)
    if report["state"]!="SYNTHETIC_SIGNED_CRITERIA_MATCH":
        raise ValueError("Source measurement not qualified")
    recorded=c.execute(text(f"""UPDATE {EVENT} SET proof=CAST(:proof AS jsonb),
       assessment_digest=:d,recorded_at=clock_timestamp() WHERE event_id=:e AND recorded_at IS NULL"""),
       {"proof":json.dumps(proof),"d":digest(report),"e":event_id})
    require(recorded.rowcount==1,"Source event not consumed exactly once")
    return report

def state(owner,event):
    with owner.connect() as c:
        identity(c)
        return c.execute(text(f"SELECT proof,assessment_digest,recorded_at FROM {EVENT} WHERE event_id=:e"),{"e":event}).one()

def reject(owner,event,proof):
    try:
        with owner.begin() as c:
            consume(c,event,proof)
    except ValueError:
        return
    raise RuntimeError("Forbidden source event acceptance")

def prepare_fixture(owner):
    key=Ed25519PrivateKey.generate()
    event=token_hex(32);signed={}
    def source(raw):
        signed.update(proof=sign_measurement(raw,key_id="fixture-source",event_id=event,private_key=key),
                      measurement_hash=hashlib.sha256(raw).hexdigest())
    field=measured_handover(owner,source_signer=source)
    criterion=field["criterion"];packet=field["packet"];proof=signed["proof"]
    require(signed["measurement_hash"]==packet["evidence"][0]["content_hash"],"Capture bytes changed")
    policy={"contract":CONTRACT,"synthetic":True,"key_id":"fixture-source",
        "public_key_hex":key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
        **{k:criterion[k] for k in ("organization_id","task_id","observer_id","observer_org_id","instrument_id","calibration_ref")},
        "calibration_record_digest":digest({"synthetic":True,"ref":criterion["calibration_ref"]}),
        "key_valid_from":100,"key_valid_until":300,"calibration_valid_from":100,"calibration_valid_until":200,
        "range_min_kg":"0","range_max_kg":"5","max_uncertainty_kg":"0.020","revoked":False}
    return field,policy,event,proof,signed["measurement_hash"]

def run(owner):
    field,policy,event,proof,measurement_hash=prepare_fixture(owner)
    criterion=field["criterion"]
    setup(owner,field,policy,event)
    checks=1
    try:
        reject(owner,event,{**proof,"signature_hex":"0"*128});checks+=1
        reject(owner,event,{**proof,"event_id":"0"*64});checks+=1
        reject(owner,"0"*64,proof);checks+=1
        require(tuple(state(owner,event))==(None,None,None),"Invalid event recorded");checks+=1
        with owner.begin() as c:
            identity(c)
            c.execute(text(f"UPDATE {POLICY} SET revoked=true WHERE key_id='fixture-source'"))
        try:
            reject(owner,event,proof);checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text(f"UPDATE {POLICY} SET revoked=false WHERE key_id='fixture-source'"))
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),
                {"h":"0"*64,"e":criterion["measurement_id"]})
        try:
            reject(owner,event,proof);checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),
                    {"h":measurement_hash,"e":criterion["measurement_id"]})
        with owner.connect() as c:
            tx=c.begin()
            try:
                tentative=consume(c,event,proof)
                require(tentative["source_signature_verified"] and not tentative["payable"],"Unexpected source assessment")
            finally:
                tx.rollback()
        require(tuple(state(owner,event))==(None,None,None),"Rollback persisted event");checks+=1
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with owner.begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    consume(c,event,proof)
                return "committed"
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            outcomes=[f.result(timeout=25) for f in fs]
        require(sorted(outcomes)==["committed","rejected"],"Concurrent source event accepted twice");checks+=2
        persisted=state(owner,event)
        require(persisted.proof==proof and persisted.assessment_digest==digest(tentative)
            and persisted.recorded_at is not None,"Persisted event binding mismatch");checks+=1
        reject(owner,event,proof);checks+=1
        with owner.begin() as c:
            identity(c)
            # Even a different event identifier cannot claim the same evidence
            # in the bounded lab ledger. Duplicate rows fail at the unique key.
            expect_sqlstate(c,f"""INSERT INTO {EVENT}(event_id,key_id,evidence_id,handover_id,criterion,
                criterion_digest,policy_digest,measurement_hash)
                SELECT repeat('c',64),key_id,evidence_id,handover_id,criterion,criterion_digest,policy_digest,
                measurement_hash FROM {EVENT}""","23505");checks+=1
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:t",{"t":criterion["task_id"]})=="EVIDENCE_PENDING","Source exceeded authority")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":criterion["task_id"]})==0,"Unexpected settlement");checks+=2
        return {"transactional_source_event_checks":checks,"signed_before_capture":True,
            "exact_committed_evidence_binding":True,"concurrent_results":sorted(outcomes),
            "replay_denied":True,"fixture_clock":True,"trusted_lab_owner":True,
            "independent_key_custody":False,"physical_outcome_verified":False,"production_authorized":False}
    finally:
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"DROP TABLE {EVENT}")
            c.exec_driver_sql(f"DROP TABLE {POLICY}")

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
        and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))

if __name__=="__main__":
    main()
