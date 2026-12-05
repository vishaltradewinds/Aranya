"""Integration proof: durable diagnostic delivery against the canonical API."""
import json
import sqlite3
from hashlib import sha256
import pytest
from sqlalchemy import text
from app.edge_outbox import Outbox,QueueError
from app.oem_interoperability import PROFILES,canonical
from app.virtual_edge import ReceiptError
from test_asu01_integration import system
from test_set_bound_telemetry import multi
from test_gateway_diagnostics import lab,register,decision,IDENT,BASE

RUN='delivery-proof'
SCOPE=dict(organization='org',unit='beat',actor='field',set_id='a')
CREDENTIAL=dict(gateway_id=IDENT['gateway_id'],key_id=IDENT['key_id'])

def queue(tmp_path):
    return Outbox(tmp_path/'gateway.sqlite',**SCOPE)

def stage(q,key,sequence=1):
    q.stage_diagnostics(run=RUN,sequence=sequence,profiles=list(PROFILES))
    return q.stage_diagnostic_delivery(run=RUN,sequence=sequence,**CREDENTIAL,private_key=key)

def attempt(q,key,send,sequence=1,**kw):
    return q.deliver_diagnostic(send,run=RUN,sequence=sequence,**CREDENTIAL,
        public_key=key.public_key(),**kw)

def transport(lab):
    _,client,_,_,_,field=lab
    def send(path,packet):
        assert path==BASE+'/'+IDENT['key_id']+'/diagnostics'
        response=client.post(path,json=packet,headers=field)
        return response.status_code,response.json()
    return send

def test_lost_receipt_restart_replays_exact_signed_bytes(tmp_path,lab):
    engine,_,key,_,_,_=lab
    row=register(lab)
    assert decision(lab,row).status_code==200
    q=queue(tmp_path);stage(q,key)
    with engine.connect() as db:
        before=(db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one(),
                db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one())
    sent=[]
    def lost(path,packet):
        sent.append(packet)
        status,_=transport(lab)(path,packet)
        assert status==201
        raise OSError('Simulated response loss after commit')
    assert attempt(q,key,lost)['outcome']=='RETRY_LATER'
    assert q.diagnostic_delivery_status()['pending']==1
    reopened=queue(tmp_path)
    def resume(path,packet):
        assert packet==sent[0]
        status,receipt=transport(lab)(path,packet)
        assert status==200
        return status,receipt
    accepted=attempt(reopened,key,resume)
    assert accepted['outcome']=='ACKNOWLEDGED'
    assert reopened.diagnostic_delivery_status()==dict(staged=1,locally_acknowledged=1,pending=0,blocked=0,simulated=True,physical_activation_authorized=False)
    assert reopened.diagnostic_status()['retained_diagnostics']==1
    again=attempt(queue(tmp_path),key,lambda *_:pytest.fail('Acknowledged record resent'))
    assert again['outcome']=='ALREADY_ACKNOWLEDGED' and again['receipt']==accepted['receipt']
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM forest_gateway_diagnostic_receipts')).scalar_one()==1
        assert (db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one(),
                db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one())==before
    raw=key.private_bytes_raw()
    assert raw not in q.path.read_bytes() and raw.hex().encode() not in q.path.read_bytes()

def test_unapproved_and_revoked_key_retained(tmp_path,lab):
    _,_,key,_,_,_=lab;row=register(lab)
    q=queue(tmp_path);stage(q,key)
    assert attempt(q,key,transport(lab))['reason']=='RECEIPT_OR_AUTHORITY'
    assert attempt(q,key,lambda *_:pytest.fail('Blocked evidence sent'))['outcome']=='BLOCKED'
    assert decision(lab,row).status_code==200
    assert attempt(q,key,transport(lab),retry_blocked=True)['outcome']=='ACKNOWLEDGED'
    stage(q,key,2)
    assert decision(lab,row,'revoke-test').status_code==200
    assert attempt(q,key,transport(lab),sequence=2)['outcome']=='BLOCKED'
    assert q.diagnostic_delivery_status()['pending']==1
    assert q.diagnostic_status()['retained_diagnostics']==2

@pytest.mark.parametrize('status',[408,429,503])
def test_transient_status_preserves_packet(tmp_path,lab,status):
    _,_,key,_,_,_=lab;q=queue(tmp_path);stage(q,key)
    assert attempt(q,key,lambda *_:(status,None))['outcome']=='RETRY_LATER'
    assert q.diagnostic_delivery_status()['pending']==1
    assert q.diagnostic_delivery_status()['blocked']==0

@pytest.mark.parametrize('field,value',[
    ('organization_id','other'),('set_id','b'),('gateway_id','other-gateway'),
    ('sequence',True),('payload_sha256','0'*64),('capture_sha256','0'*64),
    ('observation_id','invented'),('physical_units_tested',False),
    ('physical_activation_authorized',True),('received_at','2026-12-03'),
    ('current_authorization_verified',1),
])
def test_wrong_receipt_never_acknowledged(tmp_path,lab,field,value):
    _,_,key,_,_,_=lab;row=register(lab);assert decision(lab,row).status_code==200
    q=queue(tmp_path);stage(q,key)
    def wrong(path,packet):
        status,receipt=transport(lab)(path,packet)
        assert status==201
        return status,{**receipt,field:value}
    assert attempt(q,key,wrong)['reason']=='RECEIPT_OR_AUTHORITY'
    assert q.diagnostic_delivery_status()['locally_acknowledged']==0
    assert attempt(q,key,transport(lab),retry_blocked=True)['outcome']=='ACKNOWLEDGED'

def test_recomputed_cache_checksum_cannot_bypass_signature(tmp_path,lab):
    _,_,key,_,_,_=lab;q=queue(tmp_path);stage(q,key)
    with sqlite3.connect(q.path) as db:
        raw=db.execute('SELECT body FROM diagnostic_delivery').fetchone()[0]
        packet=json.loads(raw);packet['signature_hex']='0'*128
        raw=canonical(packet)
        db.execute('UPDATE diagnostic_delivery SET body=?,checksum=?',(raw,sha256(raw.encode()).hexdigest()))
    assert attempt(q,key,lambda *_:pytest.fail('Corrupt evidence sent'))['reason']=='CACHE_INTEGRITY'
    assert q.diagnostic_status()['retained_diagnostics']==1

def test_rekey_and_telemetry_drain_are_not_diagnostic_delivery(tmp_path,lab):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    _,_,key,_,_,_=lab;q=queue(tmp_path);stage(q,key)
    assert stage(q,key)['staged']==1
    with pytest.raises(QueueError,match='identity conflict'):stage(q,Ed25519PrivateKey.generate())
    assert q.drain(lambda *_:pytest.fail('Diagnostic sent via telemetry'))['outcome']=='EMPTY'
    assert q.diagnostic_delivery_status()['pending']==1

def test_bad_saved_receipt_is_not_replayed_or_trusted(tmp_path,lab):
    _,_,key,_,_,_=lab;row=register(lab);assert decision(lab,row).status_code==200
    q=queue(tmp_path);stage(q,key)
    assert attempt(q,key,transport(lab))['outcome']=='ACKNOWLEDGED'
    with sqlite3.connect(q.path) as db:
        raw=db.execute('SELECT receipt FROM diagnostic_delivery').fetchone()[0]
        value=json.loads(raw);value['set_id']='b';raw=canonical(value)
        db.execute('UPDATE diagnostic_delivery SET receipt=?,receipt_checksum=?',(raw,sha256(raw.encode()).hexdigest()))
    assert attempt(q,key,lambda *_:pytest.fail('Corrupt acknowledgement resent'))['reason']=='CACHE_INTEGRITY'
