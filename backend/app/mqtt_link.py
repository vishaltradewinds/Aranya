"""Synthetic MQTT request/receipt contract; canonical HTTP intake remains authoritative."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType
from .virtual_edge import SET_DOMAIN, ReceiptError
from .virtual_lab import VirtualFrame
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature


class LinkError(ReceiptError, ValueError):
    pass


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def decode(raw):
    if not isinstance(raw,bytes) or not 1 <= len(raw) <= 8192:
        raise LinkError('Invalid message size')
    try:
        obj=json.loads(raw)
        if not isinstance(obj,dict) or canonical(obj)!=raw:
            raise LinkError('Noncanonical message')
        return obj
    except (ValueError,TypeError,RecursionError) as exc:
        raise LinkError('Invalid message') from exc


@dataclass(frozen=True)
class Binding:
    organization: str
    unit: str
    actor: str
    set_id: str
    key_id: str
    device: str
    public_key_hex: str

    def __post_init__(self):
        for value in (self.organization,self.actor):
            if not isinstance(value,str) or not 1<=len(value)<=40 or value.strip()!=value:
                raise LinkError('Invalid identity')
        for value,limit in ((self.unit,40),(self.set_id,36)):
            if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,%d}'%limit,value):
                raise LinkError('Invalid scope')
        if not isinstance(self.key_id,str) or not re.fullmatch(r'[a-z0-9-]{1,36}',self.key_id):
            raise LinkError('Invalid key')
        if self.device not in ('camera-01','gas-01','weather-01') or not re.fullmatch(r'[0-9a-f]{64}',self.public_key_hex):
            raise LinkError('Invalid device credentials')

    @property
    def request_topic(self): return f'aranya/lab/v2/{self.key_id}/telemetry'

    @property
    def receipt_topic(self): return f'aranya/lab/v2/{self.key_id}/receipt'

    @property
    def path(self): return f'/api/v1/virtual-lab/units/{self.unit}/telemetry'


def validate_packet(binding,packet):
    if not isinstance(packet,dict) or set(packet)!={'payload_hex','signature_hex'}:
        raise LinkError('Invalid envelope')
    raw_hex,sig=packet['payload_hex'],packet['signature_hex']
    if not isinstance(raw_hex,str) or not re.fullmatch(r'[0-9a-f]{2,4096}',raw_hex) or not isinstance(sig,str) or not re.fullmatch(r'[0-9a-f]{128}',sig):
        raise LinkError('Invalid envelope encoding')
    try:
        raw=bytes.fromhex(raw_hex); data=decode(raw)
        if set(data)!={'organization_id','unit_id','actor_id','set_id','key_id','frame'}:
            raise LinkError('Invalid payload fields')
        if tuple(data[k] for k in ('organization_id','unit_id','actor_id','set_id','key_id'))!=(binding.organization,binding.unit,binding.actor,binding.set_id,binding.key_id):
            raise LinkError('Scope mismatch')
        frame=VirtualFrame.model_validate_json(canonical(data['frame']))
        if frame.device!=binding.device or frame.model_dump(mode='json')!=data['frame']:
            raise LinkError('Device mismatch')
        frame.observation()
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(binding.public_key_hex)).verify(bytes.fromhex(sig),SET_DOMAIN+raw)
    except (ValueError,TypeError,InvalidSignature) as exc:
        raise LinkError('Invalid signed device payload') from exc
    return sha256(canonical(packet)).hexdigest()


class Bridge:
    def __init__(self,bindings,forward):
        bindings=tuple(bindings)
        self.bindings=MappingProxyType({b.request_topic:b for b in bindings})
        if not bindings or len(self.bindings)!=len(bindings):
            raise LinkError('Unique device binding required')
        self.forward=forward

    def receive(self,topic,raw,*,retained=False):
        """Return exact receipt topic and bytes. No broker ack is an API receipt."""
        b=self.bindings.get(topic)
        if retained or b is None: raise LinkError('Untrusted request topic')
        request=decode(raw)
        if set(request)!={'request_id','packet'}: raise LinkError('Invalid request')
        request_id=validate_packet(b,request['packet'])
        if request['request_id']!=request_id: raise LinkError('Invalid request identity')
        # The caller supplies a scoped operator transport for this binding.
        # The existing API independently rechecks JWT, grants, key and provisioning.
        status,receipt=self.forward(b,b.path,request['packet'])
        if type(status) is not int or not 100<=status<=599: raise LinkError('Invalid HTTP status')
        if status not in (200,201): receipt=None
        result=canonical({'request_id':request_id,'http_status':status,'receipt':receipt})
        if len(result)>8192: raise LinkError('Oversized receipt')
        return b.receipt_topic,result


def make_transport(bindings,exchange):
    """Outbox-compatible transport; exchange must use exact topics and QoS 1."""
    bindings=tuple(bindings); by_key={b.key_id:b for b in bindings}
    if not bindings or len(by_key)!=len(bindings): raise LinkError('Unique device binding required')
    def send(path,packet):
        try:
            raw=bytes.fromhex(packet['payload_hex']); key=decode(raw)['key_id']; b=by_key[key]
        except (ValueError,TypeError,KeyError) as exc: raise LinkError('Unknown key') from exc
        if path!=b.path: raise LinkError('Wrong API path')
        request_id=validate_packet(b,packet)
        topic,raw_receipt,retained=exchange(b,canonical({'request_id':request_id,'packet':packet}))
        if retained or topic!=b.receipt_topic: raise LinkError('Invalid receipt topic')
        reply=decode(raw_receipt)
        if set(reply)!={'request_id','http_status','receipt'} or reply['request_id']!=request_id or type(reply['http_status']) is not int or not 100<=reply['http_status']<=599:
            raise LinkError('Invalid receipt identity')
        return reply['http_status'],reply['receipt']
    return send


def mosquitto_acl(bindings,bridge_user='aranya-bridge'):
    """Exact topic ACL; use broker-generated passwords and deny anonymous access."""
    bindings=tuple(sorted(bindings,key=lambda b:b.key_id))
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',bridge_user) or not bindings or len({b.key_id for b in bindings})!=len(bindings):
        raise LinkError('Invalid ACL identities')
    if bridge_user in {'device-'+b.key_id for b in bindings}: raise LinkError('Bridge/device identity conflict')
    rows=[]
    for b in bindings:
        rows += ['user device-'+b.key_id,'topic write '+b.request_topic,'topic read '+b.receipt_topic,'']
    rows += ['user '+bridge_user]
    for b in bindings: rows += ['topic read '+b.request_topic,'topic write '+b.receipt_topic]
    return '\n'.join(rows)+'\n'
