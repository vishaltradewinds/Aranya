"""Offline synthetic FSI-style adapter; no official feed or fire confirmation."""
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
import re

GRID = 'ARANYA-SYNTHETIC-LOCAL-GRID/1'
FORMAT = 'ARANYA-FSI-FIXTURE/1'
HEADER = ('format','grid','alert_id','sensor','detected_at','x','y','simulated')
RESOLUTION = {'MODIS':1000,'VIIRS':375}  # Nominal FSI reference, not local-grid accuracy.
MAX_BYTES = 65536
MAX_ROWS = 100


@dataclass(frozen=True)
class Alert:
    alert_id: str
    sensor: str
    detected_at: datetime
    x: int
    y: int


@dataclass(frozen=True)
class Batch:
    sha256: str
    alerts: tuple[Alert, ...]


def timestamp(value):
    if not isinstance(value,str) or len(value)>40:
        raise ValueError('Invalid detection timestamp')
    dt=datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError('Explicit timezone required')
    return dt.astimezone(timezone.utc)


def parse_fixture(raw: bytes) -> Batch:
    if type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:
        raise ValueError('Invalid fixture size')
    try:
        rows=csv.reader(StringIO(raw.decode('utf-8'),newline=''),strict=True)
        if tuple(next(rows,()))!=HEADER:
            raise ValueError('Unsupported synthetic schema')
        alerts=[]; seen=set()
        for row in rows:
            if len(row)!=len(HEADER) or len(alerts)>=MAX_ROWS:
                raise ValueError('Invalid row or fixture limit')
            version,grid,ref,sensor,observed,x,y,simulated=row
            if version!=FORMAT or grid!=GRID or simulated!='true' or sensor not in RESOLUTION:
                raise ValueError('Only synthetic MODIS/VIIRS fixtures accepted')
            if not re.fullmatch(r'SYN-[A-Za-z0-9_-]{1,48}',ref) or ref in seen:
                raise ValueError('Invalid or duplicate fixture identifier')
            if not all(re.fullmatch(r'[0-9]{1,7}',v) and int(v)<=1000000 for v in (x,y)):
                raise ValueError('Invalid synthetic coordinate')
            alerts.append(Alert(ref,sensor,timestamp(observed),int(x),int(y)))
            seen.add(ref)
        if not alerts:
            raise ValueError('Empty fixture')
    except (csv.Error,UnicodeError,OverflowError) as exc:
        raise ValueError('Invalid fixture encoding or structure') from exc
    return Batch(sha256(raw).hexdigest(),tuple(alerts))


def compare_fixture(raw, snapshot, *, radius, window_seconds):
    """Compare only with a trusted server-produced synthetic assessment projection.

    Current position is not a historical location. Matches are illustrative
    temporal/spatial candidates, never calibrated correlation or incident proof.
    """
    batch=parse_fixture(raw)
    if type(radius) is not int or not 0<=radius<=1000000 or type(window_seconds) is not int or not 0<=window_seconds<=86400:
        raise ValueError('Invalid comparison limits')
    if (snapshot.get('grid')!=GRID or snapshot.get('simulated') is not True
            or snapshot.get('operational_incident') is not False or snapshot.get('physical_activation_authorized') is not False
            or snapshot.get('position_at_event_verified') is not False):
        raise ValueError('Untrusted assessment mode')
    point=snapshot['current_set_position']; x,y=point['x'],point['y']
    if not all(type(v) is int and 0<=v<=1000000 for v in (x,y)):
        raise ValueError('Invalid set position')
    evidence=snapshot['evidence']
    if not isinstance(evidence,list) or len(evidence)>100:
        raise ValueError('Invalid evidence limit')
    candidates=[]
    for alert in batch.alerts:
        if (alert.x-x)**2+(alert.y-y)**2>radius**2:
            continue
        links=[]
        for row in evidence:
            observation=row['observation']
            if observation is None or abs((timestamp(row['observed_at'])-alert.detected_at).total_seconds())>window_seconds:
                continue
            digest=row['payload_sha256']
            if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
                raise ValueError('Invalid evidence digest')
            links.append({'payload_sha256':digest,'observation_id':observation['observation_id'],
                          'review_status':observation['review_status'],'credential_active':row['credential_active']})
        if links:
            candidates.append({'alert_id':alert.alert_id,'sensor':alert.sensor,'nominal_sensor_resolution_m':RESOLUTION[alert.sensor],
                               'detected_at':alert.detected_at.isoformat(),'links':links})
    return {'format':FORMAT,'fixture_sha256':batch.sha256,'alert_count':len(batch.alerts),'candidates':candidates,
            'radius_local_grid_units':radius,'window_seconds':window_seconds,'simulated':True,
            'official_source_verified':False,'position_at_event_verified':False,'confidence':None,
            'operational_incident':False,'physical_activation_authorized':False,'feedback_sent':False}


def fixture_location_review(raw, bounds):
    """Review one canonical fixture inside the existing authorized unit envelope.

    Equal sensor, UTC instant and abstract grid position may be repeated or
    distinct detections. Missing platform/product lineage prevents safe
    deduplication; preserve all source alert IDs. Not an official CRS or feed.
    """
    from .spatial_workspace import valid_bounds, contains
    batch=parse_fixture(raw)
    if not valid_bounds(bounds):
        raise ValueError('Invalid synthetic unit envelope')
    groups={}
    boundary=[]; interior=[]
    for alert in batch.alerts:
        point={'x':alert.x,'y':alert.y}
        if not contains(bounds,point):
            raise ValueError('Fixture outside current envelope')
        on_edge=(alert.x in (bounds['xmin'],bounds['xmax']) or
                 alert.y in (bounds['ymin'],bounds['ymax']))
        (boundary if on_edge else interior).append(alert.alert_id)
        key=(alert.sensor,alert.detected_at.isoformat(),alert.x,alert.y)
        groups.setdefault(key,[]).append(alert.alert_id)
    coincident=[sorted(ids) for _,ids in sorted(groups.items()) if len(ids)>1]
    return {'contract':'ARANYA-SYNTHETIC-FIXTURE-LOCATION-REVIEW/1',
            'fixture_sha256':batch.sha256,'grid':GRID,'alert_count':len(batch.alerts),
            'interior_alert_ids':sorted(interior),'boundary_alert_ids':sorted(boundary),
            'coincident_alert_id_groups':coincident,
            'coincident_group_count':len(coincident),
            'source_records_removed':0,'deduplication_authorized':False,
            'jurisdiction_verified':False,'geographic_location_verified':False,
            'position_at_event_verified':False,'official_source_verified':False,
            'operational_incident':False,'physical_activation_authorized':False,
            'simulated':True}
