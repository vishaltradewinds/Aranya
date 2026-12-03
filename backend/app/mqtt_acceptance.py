"""Disposable Linux CI broker harness for the synthetic end-to-end journey.
Never used by the application server, never deploys an external broker.
"""
from contextlib import contextmanager
from multiprocessing import get_context
from pathlib import Path
from secrets import token_hex
from shutil import chown
from subprocess import DEVNULL, Popen, TimeoutExpired, run
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import os
import socket
import ssl

from .lab_demo import ORG, UNIT, SET, require
from .mqtt_link import Binding, Bridge, make_transport, mosquitto_acl
from .mqtt_runtime import make_exchange, serve_bridge

HOST, PORT = '127.0.0.1', 18883


def probe(cafile, user, password, *, topic=None):
    """MQTT 5 exposes negative PUBACK reason codes rather than MQTT 3.1.1 ambiguity."""
    import paho.mqtt.client as mqtt
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5, reconnect_on_failure=False)
    if user is not None:
        client.username_pw_set(user, password)
    client.tls_set_context(ssl.create_default_context(cafile=cafile))
    state = {}
    def connected(c, _, flags, reason, props):
        state['connection_denied'] = reason.is_failure
        if topic is not None and not reason.is_failure:
            require(c.publish(topic, b'acceptance-acl-probe', qos=1, retain=False).rc == 0, 'Probe publish failed')
    def published(c, _, mid, reason, props):
        state['publish_denied'] = reason.is_failure
    client.on_connect = connected
    client.on_publish = published
    try:
        require(client.connect(HOST, PORT, keepalive=15) == 0, 'Probe socket failed')
        deadline = monotonic() + 10
        while 'connection_denied' not in state or (topic is not None and not state['connection_denied'] and 'publish_denied' not in state):
            require(monotonic() < deadline, 'MQTT probe timeout')
            rc = client.loop(timeout=.2)
            if rc != 0 and not state.get('connection_denied'):
                raise RuntimeError('MQTT probe interrupted')
        return state
    finally:
        client.disconnect()


@contextmanager
def broker_transport(keys, request):
    """Generate ephemeral credentials, run broker and bridge, then yield actual transport."""
    from .runtime_config import load_runtime
    runtime = load_runtime(os.environ)
    require(runtime.integrated_lab and runtime.environment == 'test' and runtime.simulation and os.geteuid() == 0,
            'Disposable Linux integrated lab required')
    bindings = [Binding(ORG, UNIT, 'field', SET, key.key_id, device,
                        key.private_key.public_key().public_bytes_raw().hex()) for device, key in sorted(keys.items())]
    passwords = {'device-'+b.key_id: token_hex(24) for b in bindings}
    passwords['aranya-bridge'] = token_hex(24)
    with TemporaryDirectory(prefix='aranya-mqtt-ci-') as temp:
        directory = Path(temp)
        cert, keyfile, passwd, acl, config = [directory / n for n in ('server.crt','server.key','passwd','acl','mosquitto.conf')]
        run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1',
             '-addext','subjectAltName=IP:127.0.0.1','-keyout',str(keyfile),'-out',str(cert)], check=True, stdout=DEVNULL, stderr=DEVNULL, timeout=30)
        for i,(user,password) in enumerate(passwords.items()):
            run(['mosquitto_passwd','-b',*(['-c'] if i==0 else []),str(passwd),user,password],
                check=True,stdout=DEVNULL,stderr=DEVNULL,timeout=10)
        acl.write_text(mosquitto_acl(bindings))
        config.write_text(f'''listener {PORT} {HOST}
allow_anonymous false
password_file {passwd}
acl_file {acl}
certfile {cert}
keyfile {keyfile}
tls_version tlsv1.2
retain_available false
max_packet_size 16384
persistence false
user mosquitto
''')
        for file in (cert,keyfile,passwd,acl,config):
            file.chmod(0o600)
            chown(file,user='mosquitto',group='mosquitto')
        chown(directory,user='mosquitto',group='mosquitto')
        # Private directory stays mode 0700; root CI client can read the certificate.
        broker = Popen(['mosquitto','-c',str(config)],stdout=DEVNULL,stderr=DEVNULL)
        child = None
        try:
            context = ssl.create_default_context(cafile=str(cert))
            deadline = monotonic()+15
            while True:
                require(broker.poll() is None and monotonic()<deadline,'Private broker failed to start')
                try:
                    with socket.create_connection((HOST,PORT),timeout=1) as sock:
                        with context.wrap_socket(sock,server_hostname=HOST): pass
                    break
                except OSError:
                    sleep(.2)
            a,b = bindings[:2]
            user = 'device-'+a.key_id
            require(probe(str(cert),None,None).get('connection_denied') is True,'Anonymous MQTT access not denied')
            require(probe(str(cert),user,'invalid-password').get('connection_denied') is True,'Bad MQTT password not denied')
            for topic in (b.request_topic,a.receipt_topic):
                result=probe(str(cert),user,passwords[user],topic=topic)
                require(result=={'connection_denied':False,'publish_denied':True},'MQTT write isolation failed')
            print('Native TLS MQTT authentication and write ACL probes: 4/4 passed',flush=True)
            ctx=get_context('fork')
            ready=ctx.Event()
            bridge=Bridge(bindings,lambda binding,path,packet:request('field',path,packet))
            child=ctx.Process(target=serve_bridge,args=(bridge,HOST,PORT,str(cert),'aranya-bridge',passwords['aranya-bridge']),kwargs={'ready':ready.set},daemon=True)
            child.start()
            require(ready.wait(10) and child.is_alive(),'MQTT bridge subscription not ready')
            exchange=make_exchange(HOST,PORT,str(cert),lambda binding:passwords['device-'+binding.key_id])
            yield make_transport(bindings,exchange)
        finally:
            if child is not None and child.pid is not None:
                child.terminate()
                child.join(5)
                if child.is_alive():
                    child.kill()
                    child.join(5)
            broker.terminate()
            try:
                broker.wait(timeout=5)
            except TimeoutExpired:
                broker.kill()
                broker.wait(timeout=5)
