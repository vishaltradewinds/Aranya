"""Canonical scoped synthetic satellite fixture storage and retrieval."""
import base64
from datetime import datetime, timezone
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from .fsi_adapter import parse_fixture
from .spatial_workspace import contains


class FixtureIn(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    source_base64: str = Field(min_length=4,max_length=87384,pattern=r'^[A-Za-z0-9+/]+={0,2}$')


def grant(c,p,lock,action):
    if action not in ('can_import','can_read'):
        raise ValueError('Unknown fixture action')
    q=f'''SELECT 1 FROM forest_fsi_grants WHERE organization_id=:org AND unit_id=:unit
        AND set_id=:set AND user_id=:actor AND {action}=true'''
    if not c.execute(text(q+lock),p).first():
        raise HTTPException(404,'Satellite fixture context not found')


def decode_fixture(body,bounds):
    try:
        raw=base64.b64decode(body.source_base64,validate=True)
        if base64.b64encode(raw).decode('ascii')!=body.source_base64:
            raise ValueError('Noncanonical base64')
        batch=parse_fixture(raw)
        if any(not contains(bounds,{'x':a.x,'y':a.y}) for a in batch.alerts):
            raise ValueError('Outside synthetic unit envelope')
    except (ValueError,OverflowError):
        raise HTTPException(422,'Invalid or out-of-scope synthetic satellite fixture') from None
    return raw,batch


def load_fixture(c,p,lock):
    row=c.execute(text('''SELECT source_bytes,alert_count,received_at FROM forest_satellite_fixtures
        WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND sha256=:sha'''+lock),p).mappings().one_or_none()
    if row is None:
        raise HTTPException(404,'Satellite fixture not found')
    try:
        raw=bytes(row['source_bytes']); batch=parse_fixture(raw)
        if batch.sha256!=p['sha'] or len(batch.alerts)!=row['alert_count']:
            raise ValueError('Source digest mismatch')
    except (ValueError,TypeError,OverflowError):
        raise HTTPException(409,'Satellite fixture integrity failure') from None
    return raw,batch,row['received_at']


def store_fixture(c,p,lock,raw,batch):
    q={**p,'sha':batch.sha256,'raw':raw,'count':len(batch.alerts),'received':datetime.now(timezone.utc).isoformat()}
    inserted=c.execute(text('''INSERT INTO forest_satellite_fixtures
        (organization_id,unit_id,set_id,sha256,submitted_by,source_bytes,alert_count,received_at)
        VALUES (:org,:unit,:set,:sha,:actor,:raw,:count,:received)
        ON CONFLICT (organization_id,unit_id,set_id,sha256) DO NOTHING'''),q).rowcount
    previous,_,received=load_fixture(c,q,lock)
    if previous!=raw:
        raise HTTPException(409,'Satellite fixture identity conflict')
    return inserted==1,{'fixture_sha256':batch.sha256,'alert_count':len(batch.alerts),'received_at':received,
        'simulated':True,'official_source_verified':False,'physical_activation_authorized':False,'feedback_sent':False}
