"""Optional Paho transport for a private TLS Mosquitto lab; no physical activation."""
import argparse
import json
import os
import ssl
from pathlib import Path
from time import monotonic
from uuid import uuid4
from .edge_outbox import Outbox
from .mqtt_link import Binding, Bridge, LinkError, decode, make_transport, mosquitto_acl
from .virtual_edge import localhost_transport


def client_for(username,password,cafile):
    import paho.mqtt.client as mqtt
    if not password: raise ValueError('Broker password required')
    context=ssl.create_default_context(cafile=cafile)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='aranya-'+uuid4().hex,protocol=mqtt.MQTTv311,clean_session=True,reconnect_on_failure=False)
    client.username_pw_set(username,password)
    client.tls_set_context(context)
    return client


def make_exchange(host,port,cafile,password_for,*,timeout=15,factory=client_for):
    if not 1<=timeout<=60 or not 1<=port<=65535: raise ValueError('Invalid transport limits')
    def exchange(binding,raw):
        client=factory('device-'+binding.key_id,password_for(binding),cafile)
        state={'subscribed':False,'error':False,'message':None}
        request_id=decode(raw)['request_id']
        def connected(c,_,flags,reason,props):
            if reason.is_failure or c.subscribe(binding.receipt_topic,qos=1)[0]!=0: state['error']=True
        def subscribed(c,_,mid,reasons,props):
            if len(reasons)!=1 or reasons[0].is_failure or reasons[0]!=1: state['error']=True
            else: state['subscribed']=True
        def message(c,_,msg):
            if msg.topic!=binding.receipt_topic or msg.retain or msg.qos!=1:
                state['error']=True;return
            try:
                if decode(msg.payload)['request_id']==request_id:
                    state['message']=(msg.topic,msg.payload,msg.retain)
            except (ValueError,KeyError):state['error']=True
        client.on_connect=connected;client.on_subscribe=subscribed;client.on_message=message
        deadline=monotonic()+timeout
        def until(predicate):
            while not predicate():
                if state['error']:raise LinkError('Broker protocol rejected')
                if monotonic()>=deadline or client.loop(timeout=.2)!=0:raise OSError('MQTT exchange interrupted')
            if state['error']:raise LinkError('Broker protocol rejected')
        try:
            if client.connect(host,port,keepalive=30)!=0:raise OSError('MQTT connection failed')
            until(lambda:state['subscribed'])
            if client.publish(binding.request_topic,raw,qos=1,retain=False).rc!=0:raise OSError('MQTT publish failed')
            until(lambda:state['message'] is not None)
            return state['message']
        finally:client.disconnect()
    return exchange


def serve_bridge(bridge,host,port,cafile,username,password,*,ready=None):
    client=client_for(username,password,cafile)
    def connected(c,_,flags,reason,props):
        if reason.is_failure or c.subscribe([(topic,1) for topic in bridge.bindings])[0]!=0:c.disconnect()
    def subscribed(c,_,mid,reasons,props):
        if len(reasons)!=len(bridge.bindings) or any(r.is_failure or r!=1 for r in reasons):c.disconnect()
        elif ready is not None:ready()
    def message(c,_,msg):
        if msg.qos!=1:return
        try:topic,receipt=bridge.receive(msg.topic,msg.payload,retained=msg.retain)
        except (LinkError,OSError,ValueError):return
        if c.publish(topic,receipt,qos=1,retain=False).rc!=0:c.disconnect()
    client.on_connect=connected;client.on_subscribe=subscribed;client.on_message=message
    if client.connect(host,port,keepalive=30)!=0:raise OSError('Broker connection failed')
    try:client.loop_forever()
    finally:client.disconnect()


def main():
    parser=argparse.ArgumentParser(description='Virtual ASU MQTT lab adapter')
    parser.add_argument('action',choices=['acl','bridge','drain'])
    parser.add_argument('--config',required=True);parser.add_argument('--queue')
    parser.add_argument('--set-id');parser.add_argument('--capacity',type=int,default=1000)
    parser.add_argument('--retry-blocked',action='store_true')
    args=parser.parse_args()
    try:
        config=json.loads(Path(args.config).read_text(encoding='utf-8'))
        bindings=[Binding(**row['binding']) for row in config['devices']]
        by_key={b.key_id:row for b,row in zip(bindings,config['devices'])}
        if len(by_key)!=len(bindings):raise LinkError('Duplicate device')
        if args.action=='acl':print(mosquitto_acl(bindings),end='');return
        host,port,cafile=config['host'],config['port'],config['ca_file']
        if args.action=='bridge':
            def forward(b,path,packet):
                token=os.environ[by_key[b.key_id]['operator_token_env']]
                return localhost_transport(config.get('api_port',8000),token)(path,packet)
            serve_bridge(Bridge(bindings,forward),host,port,cafile,'aranya-bridge',os.environ['ARANYA_MQTT_BRIDGE_PASSWORD'])
        else:
            selected=[b for b in bindings if b.set_id==args.set_id]
            scopes={(b.organization,b.unit,b.actor,b.set_id) for b in selected}
            if len(scopes)!=1 or not args.queue:raise LinkError('Exact queue scope required')
            org,unit,actor,set_id=scopes.pop()
            q=Outbox(args.queue,organization=org,unit=unit,actor=actor,set_id=set_id,capacity=args.capacity)
            exchange=make_exchange(host,port,cafile,lambda b:os.environ[by_key[b.key_id]['broker_password_env']])
            result=q.drain(make_transport(selected,exchange),retry_blocked=args.retry_blocked)
            print(json.dumps(result))
            if result['outcome'] in ('BLOCKED','RETRY_LATER'):parser.exit(2)
    except (OSError,ValueError,KeyError,TypeError,ImportError):
        parser.exit(1,'MQTT lab operation failed; check private configuration and dependencies.\n')


if __name__=='__main__':main()
