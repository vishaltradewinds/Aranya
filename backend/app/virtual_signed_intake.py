"""Fixture-only Ed25519 intake; device keys never imply operational authority."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import inspect, text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits
from .virtual_lab import VirtualFrame
from .wildfire_observation import _AUTHORITY, _INSERT, _GET

DOMAIN = b'ARANYA/virtual-telemetry/v1\x00'
SET_DOMAIN = b'ARANYA/virtual-telemetry/v2\x00'


class SignedPayload(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    organization_id: str = Field(min_length=1, max_length=40)
    unit_id: str = Field(min_length=1, max_length=40)
    actor_id: str = Field(min_length=1, max_length=40)
    key_id: str = Field(pattern=r'^[a-z0-9-]{1,36}$')
    frame: VirtualFrame

    def canonical(self):
        return json.dumps(self.model_dump(mode='json'), sort_keys=True,
                          separators=(',', ':'), ensure_ascii=True).encode('ascii')


class SetSignedPayload(SignedPayload):
    set_id: str = Field(pattern=r'^[A-Za-z0-9_-]{1,36}
    model_config = ConfigDict(extra='forbid', strict=True)
    payload_hex: str = Field(min_length=2, max_length=4096, pattern=r'^[0-9a-f]+$')
    signature_hex: str = Field(pattern=r'^[0-9a-f]{128}$')


def make_signed_router(engine, *, simulation: bool, legacy_fixture: bool = False):
    router = APIRouter(prefix='/api/v1/virtual-lab', tags=['virtual-signed-intake'])

    @router.post('/units/{unit_id}/telemetry', status_code=201)
    def ingest(envelope: Envelope, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               principal: Principal = Depends(current_forest_principal)):
        if not simulation or not role_permits(principal.role, 'telemetry:submit'):
            raise HTTPException(403, 'Virtual intake not permitted')
        try:
            raw = bytes.fromhex(envelope.payload_hex)
            payload = (SignedPayload if legacy_fixture else SetSignedPayload).model_validate_json(raw)
            if raw != payload.canonical():
                raise ValueError('Noncanonical payload')
            observation = payload.frame.observation()
        except (ValueError, ValidationError, RecursionError):
            raise HTTPException(422, 'Invalid virtual payload') from None
        if (payload.organization_id, payload.unit_id, payload.actor_id) != (principal.organization_id, unit_id, principal.user_id):
            raise HTTPException(404, 'Virtual device context not found')
        p = {'org': principal.organization_id, 'unit': unit_id, 'actor': principal.user_id,
             'role': principal.role.value, 'key': payload.key_id, 'device': payload.frame.device,
             'run': payload.frame.run, 'seq': payload.frame.sequence,
             'raw': envelope.payload_hex, 'sig': envelope.signature_hex, 'hash': sha256(raw).hexdigest()}
        if not legacy_fixture:
            p['set'] = payload.set_id
        with engine.begin() as c:
            if c.dialect.name == 'sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                lock = ''
            elif c.dialect.name == 'postgresql':
                lock = ' FOR SHARE'
            else:
                raise HTTPException(503, 'Unsupported database')
            if not c.execute(text(_AUTHORITY + (lock + ' OF a,g,f,o,u' if lock else '')), p).first():
                raise HTTPException(404, 'Virtual device context not found')
            if legacy_fixture:
                # Historical tests only. Never accept legacy traffic on a migrated registry.
                if any(col['name'] == 'set_id' for col in inspect(c).get_columns('virtual_device_keys')):
                    raise HTTPException(403, 'Legacy telemetry disabled')
                query = '''SELECT public_key_hex FROM virtual_device_keys WHERE id=:key
                    AND organization_id=:org AND unit_id=:unit AND actor_id=:actor AND device=:device AND active=true'''
                key = c.execute(text(query + lock), p).scalar_one_or_none()
            else:
                query = '''SELECT k.public_key_hex FROM virtual_device_keys k
                    JOIN forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
                    JOIN forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
                    WHERE k.id=:key AND k.organization_id=:org AND k.unit_id=:unit AND k.actor_id=:actor
                    AND k.device=:device AND k.set_id=:set AND k.active=true AND s.active=true AND g.active=true'''
                key = c.execute(text(query + (lock + ' OF k,s,g' if lock else '')), p).scalar_one_or_none()
            try:
                if key is None:
                    raise ValueError('Missing key')
                Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(p['sig']), (DOMAIN if legacy_fixture else SET_DOMAIN) + raw)
            except (ValueError, InvalidSignature):
                raise HTTPException(401, 'Invalid virtual device credentials') from None
            # Reserve durable receipt before creating any observation. Concurrent identical requests serialize on the unique key.
            inserted = c.execute(text('''INSERT INTO virtual_signed_events
                (key_id,run,sequence,payload_hex,signature_hex,payload_sha256)
                VALUES (:key,:run,:seq,:raw,:sig,:hash) ON CONFLICT (key_id,run,sequence) DO NOTHING'''), p).rowcount
            old = c.execute(text('''SELECT payload_hex,signature_hex,observation_id FROM virtual_signed_events
                WHERE key_id=:key AND run=:run AND sequence=:seq'''), p).mappings().one()
            if old['payload_hex'] != p['raw'] or old['signature_hex'] != p['sig']:
                raise HTTPException(409, 'Virtual event identity conflict')
            obs_id = old['observation_id']
            if inserted == 1 and observation is not None:
                canonical = {k: observation[k] for k in ('kind','observed_at','note','simulated')}
                p.update(id=str(uuid4()), event=f"signed:{p['key']}:{p['run']}:{p['seq']}",
                         kind=observation['kind'], observed=observation['observed_at'], note=observation['note'],
                         digest=sha256(json.dumps(canonical, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest(),
                         received=datetime.now(timezone.utc).isoformat())
                c.execute(_INSERT, p)
                row = c.execute(_GET, p).mappings().one()
                if row['id'] != p['id']:
                    raise HTTPException(409, 'Observation identity conflict')
                obs_id = p['id']
                c.execute(text('''UPDATE virtual_signed_events SET observation_id=:id
                    WHERE key_id=:key AND run=:run AND sequence=:seq'''), p)
            elif inserted != 1:
                response.status_code = 200
        return {'payload_sha256': p['hash'], 'observation_id': obs_id,
                'simulated': True, 'status': 'OBSERVATION_ONLY' if obs_id else 'TELEMETRY_ONLY'}

    return router
)


class Envelope(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    payload_hex: str = Field(min_length=2, max_length=4096, pattern=r'^[0-9a-f]+$')
    signature_hex: str = Field(pattern=r'^[0-9a-f]{128}$')


def make_signed_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/virtual-lab', tags=['virtual-signed-intake'])

    @router.post('/units/{unit_id}/telemetry', status_code=201)
    def ingest(envelope: Envelope, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               principal: Principal = Depends(current_forest_principal)):
        if not simulation or not role_permits(principal.role, 'telemetry:submit'):
            raise HTTPException(403, 'Virtual intake not permitted')
        try:
            raw = bytes.fromhex(envelope.payload_hex)
            payload = SignedPayload.model_validate_json(raw)
            if raw != payload.canonical():
                raise ValueError('Noncanonical payload')
            observation = payload.frame.observation()
        except (ValueError, ValidationError, RecursionError):
            raise HTTPException(422, 'Invalid virtual payload') from None
        if (payload.organization_id, payload.unit_id, payload.actor_id) != (principal.organization_id, unit_id, principal.user_id):
            raise HTTPException(404, 'Virtual device context not found')
        p = {'org': principal.organization_id, 'unit': unit_id, 'actor': principal.user_id,
             'role': principal.role.value, 'key': payload.key_id, 'device': payload.frame.device,
             'run': payload.frame.run, 'seq': payload.frame.sequence,
             'raw': envelope.payload_hex, 'sig': envelope.signature_hex, 'hash': sha256(raw).hexdigest()}
        with engine.begin() as c:
            if c.dialect.name == 'sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                lock = ''
            elif c.dialect.name == 'postgresql':
                lock = ' FOR SHARE'
            else:
                raise HTTPException(503, 'Unsupported database')
            if not c.execute(text(_AUTHORITY + (lock + ' OF a,g,f,o,u' if lock else '')), p).first():
                raise HTTPException(404, 'Virtual device context not found')
            key = c.execute(text('''SELECT public_key_hex FROM virtual_device_keys WHERE id=:key
                AND organization_id=:org AND unit_id=:unit AND actor_id=:actor AND device=:device AND active=true''' + lock), p).scalar_one_or_none()
            try:
                if key is None:
                    raise ValueError('Missing key')
                Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(p['sig']), DOMAIN + raw)
            except (ValueError, InvalidSignature):
                raise HTTPException(401, 'Invalid virtual device credentials') from None
            # Reserve durable receipt before creating any observation. Concurrent identical requests serialize on the unique key.
            inserted = c.execute(text('''INSERT INTO virtual_signed_events
                (key_id,run,sequence,payload_hex,signature_hex,payload_sha256)
                VALUES (:key,:run,:seq,:raw,:sig,:hash) ON CONFLICT (key_id,run,sequence) DO NOTHING'''), p).rowcount
            old = c.execute(text('''SELECT payload_hex,signature_hex,observation_id FROM virtual_signed_events
                WHERE key_id=:key AND run=:run AND sequence=:seq'''), p).mappings().one()
            if old['payload_hex'] != p['raw'] or old['signature_hex'] != p['sig']:
                raise HTTPException(409, 'Virtual event identity conflict')
            obs_id = old['observation_id']
            if inserted == 1 and observation is not None:
                canonical = {k: observation[k] for k in ('kind','observed_at','note','simulated')}
                p.update(id=str(uuid4()), event=f"signed:{p['key']}:{p['run']}:{p['seq']}",
                         kind=observation['kind'], observed=observation['observed_at'], note=observation['note'],
                         digest=sha256(json.dumps(canonical, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest(),
                         received=datetime.now(timezone.utc).isoformat())
                c.execute(_INSERT, p)
                row = c.execute(_GET, p).mappings().one()
                if row['id'] != p['id']:
                    raise HTTPException(409, 'Observation identity conflict')
                obs_id = p['id']
                c.execute(text('''UPDATE virtual_signed_events SET observation_id=:id
                    WHERE key_id=:key AND run=:run AND sequence=:seq'''), p)
            elif inserted != 1:
                response.status_code = 200
        return {'payload_sha256': p['hash'], 'observation_id': obs_id,
                'simulated': True, 'status': 'OBSERVATION_ONLY' if obs_id else 'TELEMETRY_ONLY'}

    return router
