"""Disposable PostgreSQL relying-party challenge consumption qualification.

No permanent schema, production key registry or application API. The lab owner
acts as the trusted relying party and test key administrator. No business
record or settlement is mutated by consuming an attestation challenge.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from secrets import token_hex
from threading import Barrier
import json
from sqlalchemy import text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .commercial_attestation import TrustPolicy,ExpectedBinding,sign_documentary,verify_attestation
from .commercial_verify_worker import verify
from .commercial_verifier_snapshot import committed_packets
from .db_security_probe import identity,require,scalar

POLICY="public.aranya_probe_attestation_policy"
CHALLENGE="public.aranya_probe_attestation_challenge"

def clock(c):
    return int(scalar(c,"SELECT floor(extract(epoch FROM clock_timestamp()))::bigint"))

def setup(engine,public):
    with engine.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regclass(:p) IS NULL AND to_regclass(:n) IS NULL",{"p":POLICY,"n":CHALLENGE}),"Existing trust probe objects")
        c.exec_driver_sql(f"""CREATE TABLE {POLICY} (
            key_id text PRIMARY KEY, verifier_id text NOT NULL, public_key_hex text NOT NULL,
            organization_id text NOT NULL, kinds jsonb NOT NULL, valid_from bigint NOT NULL,
            valid_until bigint NOT NULL, revoked boolean NOT NULL DEFAULT false,
            CHECK(length(public_key_hex)=64), CHECK(valid_until>valid_from))""")
        c.exec_driver_sql(f"""CREATE TABLE {CHALLENGE} (
            challenge text PRIMARY KEY, key_id text NOT NULL REFERENCES {POLICY}(key_id),
            kind text NOT NULL CHECK(kind IN ('outcome','handover')), subject_id text NOT NULL,
            organization_id text NOT NULL, binding_digest text NOT NULL, snapshot_digest text NOT NULL,
            issued_at bigint NOT NULL, expires_at bigint NOT NULL,
            consumed_at bigint, attestation_digest text,
            CHECK(length(challenge)=64 AND length(binding_digest)=64 AND length(snapshot_digest)=64),
            CHECK(expires_at>issued_at AND expires_at-issued_at<=300),
            CHECK((consumed_at IS NULL AND attestation_digest IS NULL) OR
                (consumed_at IS NOT NULL AND attestation_digest IS NOT NULL
                 AND length(attestation_digest)=64 AND consumed_at>=issued_at AND consumed_at<expires_at)))""")
        c.exec_driver_sql(f"REVOKE ALL ON {POLICY},{CHALLENGE} FROM PUBLIC")
        now=clock(c)
        c.execute(text(f"""INSERT INTO {POLICY} VALUES
          ('fixture-key','synthetic-verifier',:public,'commercial-native-a',
           '["outcome","handover"]'::jsonb,:start,:end,false)"""),{"public":public,"start":now-10,"end":now+600})

def issue(engine,packet,key,*,expired=False):
    report=verify(packet)
    expected=ExpectedBinding(report["kind"],report["subject_id"],packet["task"]["organization_id"],
        report["binding_digest"],report["snapshot_digest"],token_hex(32))
    with engine.begin() as c:
        identity(c)
        now=clock(c)
        issued=now-2 if expired else now
        expiry=now-1 if expired else now+120
        c.execute(text(f"""INSERT INTO {CHALLENGE}
            (challenge,key_id,kind,subject_id,organization_id,binding_digest,snapshot_digest,issued_at,expires_at)
            VALUES (:challenge,'fixture-key',:kind,:subject_id,:organization_id,:binding_digest,:snapshot_digest,:issued,:expiry)"""),
            {**asdict(expected),"issued":issued,"expiry":expiry})
    envelope=sign_documentary(packet,verifier_id="synthetic-verifier",key_id="fixture-key",
        challenge=expected.challenge,issued_at=issued,expires_at=expiry,private_key=key)
    return expected.challenge,envelope

def consume(c,challenge,envelope):
    # Challenge identity and expected digests originate from the relying party,
    # not from signed input. The key row is locked against concurrent revocation.
    identity(c)
    row=c.execute(text(f"SELECT * FROM {CHALLENGE} WHERE challenge=:n FOR UPDATE"),{"n":challenge}).mappings().one_or_none()
    if row is None or row["consumed_at"] is not None:
        raise ValueError("Challenge unavailable")
    p=c.execute(text(f"SELECT * FROM {POLICY} WHERE key_id=:k FOR SHARE"),{"k":row["key_id"]}).mappings().one()
    now=clock(c)
    if not row["issued_at"]<=now<row["expires_at"]:
        raise ValueError("Challenge expired")
    policy=TrustPolicy(p["verifier_id"],p["key_id"],p["public_key_hex"],p["organization_id"],
        tuple(p["kinds"]),p["valid_from"],p["valid_until"],p["revoked"])
    expected=ExpectedBinding(row["kind"],row["subject_id"],row["organization_id"],
        row["binding_digest"],row["snapshot_digest"],row["challenge"])
    result=verify_attestation(envelope,policy=policy,expected=expected,now=now)
    if not row["issued_at"]<=result["issued_at"]<result["expires_at"]<=row["expires_at"]:
        raise ValueError("Signature outside challenge lifetime")
    # Recheck clock after cryptographic validation, while holding both locks.
    consumed=clock(c)
    if not consumed<min(row["expires_at"],result["expires_at"],p["valid_until"]):
        raise ValueError("Challenge expired during verification")
    updated=c.execute(text(f"""UPDATE {CHALLENGE} SET consumed_at=:now,attestation_digest=:d
        WHERE challenge=:n AND consumed_at IS NULL"""),
        {"now":consumed,"d":result["attestation_digest"],"n":challenge})
    require(updated.rowcount==1,"Challenge consumption did not affect exact row")
    return {**result,"nonce_consumed":True,"production_authorized":False}

def reject(engine,challenge,envelope):
    try:
        with engine.begin() as c:
            consume(c,challenge,envelope)
    except ValueError:
        return
    raise RuntimeError("Forbidden attestation consumption succeeded")

def state(engine,challenge):
    with engine.connect() as c:
        identity(c)
        return c.execute(text(f"SELECT consumed_at,attestation_digest FROM {CHALLENGE} WHERE challenge=:n"),
            {"n":challenge}).one()

def cleanup(engine):
    with engine.begin() as c:
        identity(c)
        c.exec_driver_sql(f"DROP TABLE {CHALLENGE}")
        c.exec_driver_sql(f"DROP TABLE {POLICY}")
        require(scalar(c,"SELECT to_regclass(:p) IS NULL AND to_regclass(:n) IS NULL",{"p":POLICY,"n":CHALLENGE}),"Probe cleanup failed")

def run(engine):
    packets=committed_packets(engine)
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    setup(engine,public)
    checks=0
    try:
        for packet in packets:
            challenge,env=issue(engine,packet,key)
            other,other_env=issue(engine,packet,key)
            reject(engine,challenge,{**env,"signature_hex":"0"*128});checks+=1
            reject(engine,challenge,other_env);checks+=1
            reject(engine,"0"*64,env);checks+=1
            require(tuple(state(engine,challenge))==(None,None),"Invalid signature consumed challenge");checks+=1
            expired,expired_env=issue(engine,packet,key,expired=True)
            reject(engine,expired,expired_env);checks+=1
            require(tuple(state(engine,expired))==(None,None),"Expired challenge consumed");checks+=1
            with engine.begin() as c:
                identity(c)
                c.execute(text(f"UPDATE {POLICY} SET revoked=true WHERE key_id='fixture-key'"))
            try:
                reject(engine,challenge,env);checks+=1
                require(tuple(state(engine,challenge))==(None,None),"Revoked key consumed challenge");checks+=1
            finally:
                with engine.begin() as c:
                    identity(c)
                    c.execute(text(f"UPDATE {POLICY} SET revoked=false WHERE key_id='fixture-key'"))
            with engine.connect() as c:
                tx=c.begin()
                try:
                    tentative=consume(c,challenge,env)
                    require(tentative["nonce_consumed"] and not tentative["payable"],"Unexpected tentative result")
                finally:
                    tx.rollback()
            require(tuple(state(engine,challenge))==(None,None),"Rollback consumed challenge");checks+=1
            barrier=Barrier(2,timeout=5)
            def submit():
                try:
                    with engine.begin() as c:
                        c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                        barrier.wait()
                        result=consume(c,challenge,env)
                    require(result["nonce_consumed"] and not result["production_authorized"],"Unexpected consumption result")
                    return "committed"
                except ValueError:
                    return "rejected"
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(submit) for _ in range(2)]
                results=[f.result(timeout=25) for f in futures]
            require(sorted(results)==["committed","rejected"],"Challenge consumed more than once");checks+=2
            persisted=state(engine,challenge)
            require(persisted.consumed_at is not None and persisted.attestation_digest==tentative["attestation_digest"],"Wrong persisted consumption");checks+=1
            reject(engine,challenge,env);checks+=1
            require(tuple(state(engine,other))==(None,None),"Other challenge changed");checks+=1
        return {"transactional_challenge_checks":checks,"committed_challenges":len(packets),
            "concurrent_results":["committed","rejected"],"replay_denied":True,
            "revocation_checked_under_lock":True,"rollback_verified":True,
            "trusted_lab_owner_relying_party":True,"production_authorized":False}
    finally:
        cleanup(engine)

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
        and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))

if __name__=="__main__":
    main()
