import json
import pytest
from sqlalchemy import text
from app.edge_outbox import Outbox
from app.mqtt_link import Binding, Bridge, LinkError, canonical, decode, make_transport, mosquitto_acl
from app.virtual_edge import prepare_set
from test_asu01_integration import system
from test_set_bound_telemetry import multi


@pytest.fixture
def link(multi):
    engine,client,_,keys,_,field=multi
    bindings=[Binding('org','beat','field',s,k.key_id,d,k.private_key.public_key().public_bytes_raw().hex()) for s,ks in keys.items() for d,k in ks.items()]
    calls=[]
    def forward(b,path,packet):
        calls.append((b,path,packet)); r=client.post(path,json=packet,headers=field); return r.status_code,r.json()
    bridge=Bridge(bindings,forward)
    def exchange(b,raw):
        topic,result=bridge.receive(b.request_topic,raw);return topic,result,False
    return engine,keys,bindings,calls,bridge,exchange


def items(keys,s='a'):
    return prepare_set(run='mqtt',organization='org',unit='beat',actor='field',set_id=s,keys=keys[s])


def test_bridge_outbox_and_replay(tmp_path,link):
    engine,keys,bindings,calls,bridge,exchange=link
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    q.stage(run='mqtt',keys=keys['a'])
    def interrupted(b,raw):
        result=exchange(b,raw)
        if len(calls)==2: raise OSError('lost response')
        return result
    assert q.drain(make_transport(bindings,interrupted))['pending']==4
    assert q.drain(make_transport(bindings,exchange))['delivered']==4
    assert calls[1][2]==calls[2][2]
    with engine.connect() as c: assert c.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==10


@pytest.mark.parametrize('change',['topic','retained','request-id','signature','cross-set','oversize'])
def test_bridge_denials(link,change):
    _,keys,bindings,calls,bridge,exchange=link
    item=items(keys)[0]; b=next(b for b in bindings if b.key_id==item['key_id'])
    captured=[]
    make_transport(bindings,lambda b,raw:(captured.append((b,raw)) or exchange(b,raw)))(item['path'],item['packet'])
    b,raw=captured[0];topic=b.request_topic;retained=False;req=decode(raw)
    if change=='topic':topic='aranya/lab/v2/unknown/telemetry'
    elif change=='retained':retained=True
    elif change=='request-id':req['request_id']='0'*64;raw=canonical(req)
    elif change=='signature':req['packet']['signature_hex']='00'*64;raw=canonical(req)
    elif change=='cross-set':topic=next(x.request_topic for x in bindings if x.set_id=='b' and x.device==b.device)
    elif change=='oversize':raw=b'x'*8193
    with pytest.raises(LinkError):bridge.receive(topic,raw,retained=retained)
    assert len(calls)==1


@pytest.mark.parametrize('change',['topic','retained','id'])
def test_receipt_binding(link,change):
    _,keys,bindings,_,_,exchange=link;item=items(keys)[0]
    def invalid(b,raw):
        topic,response,retained=exchange(b,raw)
        if change=='topic':topic='wrong'
        elif change=='retained':retained=True
        else:response=canonical(decode(response)|{'request_id':'0'*64})
        return topic,response,retained
    with pytest.raises(LinkError):make_transport(bindings,invalid)(item['path'],item['packet'])


def test_revoked_at_canonical_api(tmp_path,link):
    engine,keys,bindings,_,_,exchange=link
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a');q.stage(run='mqtt',keys=keys['a'])
    with engine.begin() as c:c.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE set_id='a' AND user_id='field'"))
    result=q.drain(make_transport(bindings,exchange));assert result['outcome']=='BLOCKED' and result['pending']==5


def test_acl_exact_permissions(link):
    _,_,bindings,_,_,_=link;acl=mosquitto_acl(bindings)
    assert '#' not in acl and '+' not in acl
    for b in bindings:
        assert f'user device-{b.key_id}\ntopic write {b.request_topic}\ntopic read {b.receipt_topic}\n' in acl
    with pytest.raises(LinkError):mosquitto_acl(bindings,bridge_user='device-'+bindings[0].key_id)


def test_malformed_transport_receipt_blocks_queue(tmp_path,link):
    _,keys,bindings,_,_,exchange=link
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a');q.stage(run='mqtt',keys=keys['a'])
    def bad(b,raw):
        _,receipt,_=exchange(b,raw);return 'wrong-topic',receipt,False
    assert q.drain(make_transport(bindings,bad))['outcome']=='BLOCKED'
    assert q.status()['pending']==5


def test_paho_exchange_callback_contract(link):
    from app.mqtt_runtime import make_exchange
    from types import SimpleNamespace
    _,keys,bindings,_,bridge,_=link
    item=items(keys)[0]
    class Reason:
        is_failure=False
        def __eq__(self,x):return x==1
    class FakeClient:
        def __init__(self,user):self.user=user;self.pending=[];self.disconnected=False
        def connect(self,host,port,keepalive):
            self.pending.append(lambda:self.on_connect(self,None,None,Reason(),None));return 0
        def subscribe(self,topic,qos):
            assert qos==1 and topic.endswith('/receipt')
            self.pending.append(lambda:self.on_subscribe(self,None,1,[Reason()],None));return 0,1
        def publish(self,topic,payload,qos,retain):
            assert qos==1 and not retain and self.user=='device-'+item['key_id']
            dest,receipt=bridge.receive(topic,payload)
            self.pending.append(lambda:self.on_message(self,None,SimpleNamespace(topic=dest,payload=receipt,retain=False,qos=1)))
            return SimpleNamespace(rc=0)
        def loop(self,timeout):self.pending.pop(0)();return 0
        def disconnect(self):self.disconnected=True
    clients=[]
    def factory(user,password,ca):
        assert password=='test-password' and ca=='test-ca';c=FakeClient(user);clients.append(c);return c
    exchange=make_exchange('localhost',8883,'test-ca',lambda b:'test-password',factory=factory)
    status,receipt=make_transport(bindings,exchange)(item['path'],item['packet'])
    assert status==201 and receipt['simulated'] and clients[0].disconnected
