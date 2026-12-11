import hashlib
import json
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.virtual_edge import DEVICES, DOMAIN, DeviceKey, ReceiptError, send_set, localhost_transport


@pytest.fixture
def keys():
    return {d: DeviceKey(d, Ed25519PrivateKey.generate()) for d in DEVICES}


def lab_transport(keys):
    stored = {}
    def send(path, packet):
        assert path == '/api/v1/virtual-lab/units/beat/telemetry'
        raw = bytes.fromhex(packet['payload_hex'])
        doc = json.loads(raw)
        assert (doc['organization_id'],doc['unit_id'],doc['actor_id']) == ('org','beat','field')
        frame = doc['frame']
        keys[frame['device']].private_key.public_key().verify(bytes.fromhex(packet['signature_hex']), DOMAIN+raw)
        ident = (doc['key_id'],frame['run'],frame['sequence'])
        if ident in stored:
            old_packet, receipt = stored[ident]
            assert old_packet == packet
            return 200, receipt
        candidate = frame['signal'] != 'NORMAL' and frame['device'] != 'weather-01'
        receipt = {'payload_sha256':hashlib.sha256(raw).hexdigest(),'simulated':True,
                   'status':'OBSERVATION_ONLY' if candidate else 'TELEMETRY_ONLY',
                   'observation_id':str(uuid4()) if candidate else None}
        stored[ident] = (packet, receipt)
        return 201, receipt
    return send, stored


def run(keys, send, **overrides):
    args = dict(run='test',organization='org',unit='beat',actor='field',keys=keys,send=send)
    return send_set(**(args | overrides))


def test_signed_frames_and_replay(keys):
    send, stored = lab_transport(keys)
    a = run(keys,send); b = run(keys,send)
    assert len(stored)==5
    assert not a['physical_activation_authorized'] and a['simulated']
    assert [x['http_status'] for x in a['receipts']]==[201]*5
    assert [x['http_status'] for x in b['receipts']]==[200]*5
    assert [x['observation_id'] for x in a['receipts']]==[x['observation_id'] for x in b['receipts']]
    assert sum(x['observation_id'] is not None for x in a['receipts'])==3


def test_partial_retry(keys):
    send, stored=lab_transport(keys)
    def interrupted(path,packet):
        if len(stored)==2: return 503,None
        return send(path,packet)
    with pytest.raises(ReceiptError): run(keys,interrupted)
    assert len(stored)==2
    assert [x['http_status'] for x in run(keys,send)['receipts']]==[200,200,201,201,201]


@pytest.mark.parametrize('change',[{'simulated':False},{'payload_sha256':'bad'},{'status':'OBSERVATION_ONLY'},{'observation_id':'unexpected'}])
def test_bad_receipt(keys,change):
    send,_=lab_transport(keys)
    def invalid(path,packet):
        s,r=send(path,packet);return s,r|change
    with pytest.raises(ReceiptError):run(keys,invalid)


@pytest.mark.parametrize('scope',[{'unit':'../x'},{'organization':''},{'actor':' actor'},{'run':'INVALID'}])
def test_invalid_context(keys,scope):
    with pytest.raises(ValueError):run(keys,lambda *_:pytest.fail('unexpected send'),**scope)


def test_keys(keys):
    with pytest.raises(ValueError):run({},lambda *_:pytest.fail('unexpected send'))
    keys['gas-01']=keys['camera-01']
    with pytest.raises(ValueError):run(keys,lambda *_:pytest.fail('unexpected send'))


def test_transport_validation():
    with pytest.raises(ValueError):localhost_transport(0,'token')
    with pytest.raises(ValueError):localhost_transport(8000,'')
    with pytest.raises(ValueError):localhost_transport(8000,'bad\nvalue')
