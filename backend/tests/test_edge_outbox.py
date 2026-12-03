import sqlite3
from pathlib import Path
import pytest
from sqlalchemy import text
from app.edge_outbox import Outbox, QueueError
from app.virtual_edge import DEVICES, DeviceKey
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_asu01_integration import system
from test_set_bound_telemetry import multi

SCOPE=dict(organization='org',unit='beat',actor='field',set_id='a')


def queue(tmp_path, **kw):
    return Outbox(tmp_path/'edge.sqlite',**(SCOPE|kw))


def transport(client, headers):
    def send(path,packet):
        response=client.post(path,json=packet,headers=headers)
        return response.status_code,response.json()
    return send


def test_restart_after_lost_ack(tmp_path,multi):
    engine,c,_,keys,_,field=multi
    q=queue(tmp_path)
    assert q.stage(run='offline',keys=keys['a'])['pending']==5
    send=transport(c,field)
    delivered=[]
    def lost(path,packet):
        result=send(path,packet); delivered.append(packet)
        if len(delivered)==2: raise OSError('Connection interrupted after commit')
        return result
    assert q.drain(lost)=={'pending':4,'blocked':0,'capacity':1000,'simulated':True,'delivered':1,'outcome':'RETRY_LATER','physical_activation_authorized':False}
    del q
    q=queue(tmp_path)
    seen=[]
    def resumed(path,packet):
        seen.append(packet);return send(path,packet)
    result=q.drain(resumed)
    assert result['pending']==0 and result['delivered']==4 and result['outcome']=='EMPTY'
    assert seen[0]==delivered[1]
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==10
        assert db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one()==6


def test_atomic_capacity_and_scope(tmp_path,multi):
    _,_,_,keys,_,_=multi
    q=queue(tmp_path,capacity=6)
    assert q.stage(run='one',keys=keys['a'])['pending']==5
    assert q.stage(run='one',keys=keys['a'])['pending']==5
    with pytest.raises(QueueError,match='full'): q.stage(run='two',keys=keys['a'])
    assert q.status()['pending']==5
    with pytest.raises(QueueError): queue(tmp_path,capacity=5)
    with pytest.raises(QueueError): queue(tmp_path,capacity=6,set_id='b')
    changed=dict(keys['a']); changed['camera-01']=DeviceKey(changed['camera-01'].key_id,Ed25519PrivateKey.generate())
    with pytest.raises(QueueError,match='conflict'): q.stage(run='one',keys=changed)
    assert q.status()['pending']==5


@pytest.mark.parametrize('status',[401,403,404,409,422])
def test_authority_denial_blocks_until_explicit_retry(tmp_path,multi,status):
    _,c,_,keys,_,field=multi
    q=queue(tmp_path);q.stage(run='denied',keys=keys['a'])
    assert q.drain(lambda *_:(status,None))['outcome']=='BLOCKED'
    assert q.status()['pending']==5 and q.status()['blocked']==1
    assert q.drain(lambda *_:pytest.fail('blocked packet sent'))['outcome']=='BLOCKED'
    assert queue(tmp_path).drain(transport(c,field),retry_blocked=True)['delivered']==5


def test_real_revocation_blocks(tmp_path,multi):
    engine,c,_,keys,_,field=multi
    q=queue(tmp_path);q.stage(run='revoked',keys=keys['a'])
    with engine.begin() as db: db.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE set_id='a' AND user_id='field'"))
    assert q.drain(transport(c,field))['outcome']=='BLOCKED'
    assert q.status()['pending']==5
    with engine.connect() as db: assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==5


@pytest.mark.parametrize('status',[408,429,503])
def test_transient_not_discarded(tmp_path,multi,status):
    _,_,_,keys,_,_=multi
    q=queue(tmp_path);q.stage(run='retry',keys=keys['a'])
    assert q.drain(lambda *_:(status,None))['outcome']=='RETRY_LATER'
    assert q.status()['pending']==5 and q.status()['blocked']==0


def test_invalid_receipt_and_corrupt_cache(tmp_path,multi):
    _,_,_,keys,_,_=multi
    q=queue(tmp_path);q.stage(run='corrupt',keys=keys['a'])
    assert q.drain(lambda *_:(201,{'simulated':True,'payload_sha256':'bad'}))['outcome']=='BLOCKED'
    with sqlite3.connect(q.path) as db: db.execute("UPDATE pending SET body='{}' WHERE id=(SELECT MIN(id) FROM pending)")
    assert q.drain(lambda *_:pytest.fail('corrupt packet sent'),retry_blocked=True)['outcome']=='BLOCKED'
    assert q.status()['pending']==5


def test_limit_and_no_secrets(tmp_path,multi):
    _,c,_,keys,_,field=multi
    q=queue(tmp_path);q.stage(run='bounded',keys=keys['a'])
    assert q.drain(transport(c,field),limit=2)['pending']==3
    data=q.path.read_bytes()
    for key in keys['a'].values():
        private=key.private_key.private_bytes_raw()
        assert private not in data and private.hex().encode() not in data
    assert field['Authorization'].encode() not in data
    assert queue(tmp_path).drain(transport(c,field))['delivered']==3


@pytest.mark.parametrize('field,value',[
    ('path','/unexpected/path'),('digest','0'*64),('expected','WRONG'),
    ('sequence',True),('run','wrong'),('device','other'),('key_id','wrong'),
])
def test_semantically_corrupt_cache_never_transmitted(tmp_path,multi,field,value):
    from hashlib import sha256
    import json
    from app.edge_outbox import encode
    _,_,_,keys,_,_=multi
    q=queue(tmp_path);q.stage(run='integrity',keys=keys['a'])
    with sqlite3.connect(q.path) as db:
        row=db.execute('SELECT id,body FROM pending ORDER BY id LIMIT 1').fetchone()
        item=json.loads(row[1]);item[field]=value;body=encode(item)
        db.execute('UPDATE pending SET body=?,checksum=? WHERE id=?',(body,sha256(body.encode()).hexdigest(),row[0]))
    assert q.drain(lambda *_:pytest.fail('Corrupt cache transmitted'))['outcome']=='BLOCKED'
    assert q.status()['pending']==5
    with sqlite3.connect(q.path) as db:
        assert db.execute('SELECT blocked FROM pending ORDER BY id LIMIT 1').fetchone()[0]=='CACHE_STRUCTURE'


def test_abrupt_process_exit_rolls_back_uncommitted_local_deletion(tmp_path,multi):
    import subprocess
    import sys
    _,c,_,keys,_,field=multi
    q=queue(tmp_path);q.stage(run='powerloss',keys=keys['a'])
    with sqlite3.connect(q.path) as db:
        before=db.execute('SELECT event_key,body,checksum FROM pending ORDER BY id').fetchall()
    code="""import os,sys
from app.edge_outbox import Outbox
q=Outbox(sys.argv[1],organization='org',unit='beat',actor='field',set_id='a')
with q.transaction() as db:
    db.execute('DELETE FROM pending WHERE id=(SELECT MIN(id) FROM pending)')
    os._exit(23)
"""
    result=subprocess.run([sys.executable,'-c',code,str(q.path)],timeout=20,check=False)
    assert result.returncode==23
    reopened=queue(tmp_path)
    with sqlite3.connect(reopened.path) as db:
        assert db.execute('SELECT event_key,body,checksum FROM pending ORDER BY id').fetchall()==before
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert reopened.drain(transport(c,field))['delivered']==5
    assert reopened.status()['pending']==0
