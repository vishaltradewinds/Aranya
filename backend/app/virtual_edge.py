"""ASU-01 synthetic edge sender. No physical device drivers or live operation."""
import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .edge_adapter import ScenarioSource, checked_frames

DOMAIN = b'ARANYA/virtual-telemetry/v1\x00'
SET_DOMAIN = b'ARANYA/virtual-telemetry/v2\x00'
DEVICES = frozenset({'camera-01', 'gas-01', 'weather-01'})


@dataclass(frozen=True)
class DeviceKey:
    key_id: str
    private_key: Ed25519PrivateKey


class ReceiptError(RuntimeError):
    pass


def prepare_set(*, run, organization, unit, actor, keys, set_id=None, source=None):
    """Produce signed frames without performing any network I/O."""
    if any(not isinstance(v, str) or not 1 <= len(v) <= 40 or v.strip() != v
           for v in (organization, unit, actor)) or not re.fullmatch(r'[A-Za-z0-9_-]+', unit):
        raise ValueError('Invalid virtual scope')
    if set(keys) != DEVICES or any(not re.fullmatch(r'[a-z0-9-]{1,36}', k.key_id) for k in keys.values()):
        raise ValueError('Explicit key required for each virtual device')
    if len({k.key_id for k in keys.values()}) != 3 or len({k.private_key.public_key().public_bytes_raw() for k in keys.values()}) != 3:
        raise ValueError('Each virtual device needs a distinct key')
    if set_id is not None and not re.fullmatch(r'[A-Za-z0-9_-]{1,36}', set_id):
        raise ValueError('Invalid set identifier')
    frames = checked_frames(run, (ScenarioSource() if source is None else source).read(run))
    path = f'/api/v1/virtual-lab/units/{quote(unit, safe="")}/telemetry'
    prepared = []
    for frame in frames:
        key = keys[frame.device]
        data = {'organization_id': organization, 'unit_id': unit, 'actor_id': actor,
                'key_id': key.key_id, 'frame': frame.model_dump(mode='json')}
        if set_id is not None:
            data['set_id'] = set_id
        raw = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        if len(raw) > 2048:
            raise ValueError('Signed payload exceeds ingestion limit')
        digest = hashlib.sha256(raw).hexdigest()
        packet = {'payload_hex': raw.hex(), 'signature_hex': key.private_key.sign((DOMAIN if set_id is None else SET_DOMAIN) + raw).hex()}
        expected = 'OBSERVATION_ONLY' if frame.observation() else 'TELEMETRY_ONLY'
        prepared.append({'path':path,'packet':packet,'key_id':key.key_id,'run':run,
                         'device':frame.device,'sequence':frame.sequence,'digest':digest,'expected':expected})
    return prepared


def validate_receipt(item, status, receipt):
    expected = item['expected']
    if (status not in (200, 201) or not isinstance(receipt, dict)
            or receipt.get('simulated') is not True or receipt.get('payload_sha256') != item['digest']
            or receipt.get('status') != expected or 'observation_id' not in receipt):
        raise ReceiptError(f"Frame {item['sequence']} not acknowledged (HTTP {status})")
    obs = receipt['observation_id']
    if expected == 'OBSERVATION_ONLY':
        try:
            if str(UUID(obs)) != obs:
                raise ValueError('Noncanonical UUID')
        except (ValueError, TypeError, AttributeError):
            raise ReceiptError(f"Frame {item['sequence']} missing valid observation receipt") from None
    elif obs is not None:
        raise ReceiptError(f"Frame {item['sequence']} unexpected observation")
    return {'device':item['device'],'sequence':item['sequence'],'http_status':status,
            'payload_sha256':item['digest'],'observation_id':obs,'status':expected}


def send_set(*, run, organization, unit, actor, keys, send, set_id=None):
    """Immediate delivery; persistent delivery is provided by edge_outbox."""
    items = prepare_set(run=run, organization=organization, unit=unit, actor=actor, keys=keys, set_id=set_id)
    receipts = [validate_receipt(item, *send(item['path'],item['packet'])) for item in items]
    return {'run':run,'simulated':True,'physical_activation_authorized':False,'receipts':receipts}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def localhost_transport(port, token):
    if not isinstance(port, int) or not 1 <= port <= 65535 or not token or '\r' in token or '\n' in token:
        raise ValueError('Valid local port and lab token required')
    opener = build_opener(_NoRedirect())

    def send(path, packet):
        request = Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(packet).encode(),
                          headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}, method='POST')
        try:
            with opener.open(request, timeout=10) as response:
                return response.status, json.loads(response.read(8192))
        except HTTPError as exc:
            exc.close()
            return exc.code, None
    return send


def main():
    parser = argparse.ArgumentParser(description='Send virtual ASU-01 frames to a local lab API')
    for field in ('run', 'organization', 'unit', 'actor', 'key-file', 'set-id'):
        parser.add_argument('--' + field, required=True)
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    try:
        cfg = json.loads(Path(args.key_file).read_text(encoding='utf-8'))
        keys = {device: DeviceKey(v['key_id'], Ed25519PrivateKey.from_private_bytes(bytes.fromhex(v['private_key_hex'])))
                for device, v in cfg.items()}
        result = send_set(run=args.run, organization=args.organization, unit=args.unit, actor=args.actor, keys=keys,
                          set_id=args.set_id, send=localhost_transport(args.port, os.environ.get('ARANYA_LAB_TOKEN', '')))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ReceiptError):
        parser.exit(1, 'Virtual send failed; check lab configuration and receipts. No live activation.\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
