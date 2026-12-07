"""Synthetic numerical measurement schema; not calibration or detector validation."""
from typing import Literal
from datetime import datetime, timezone
from itertools import combinations
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Canonical fixture units and conservative format bounds, not OEM specifications.
CHANNELS = {
    'air_temperature': ('weather-01', 'Cel', -90, 70),
    'relative_humidity': ('weather-01', '%', 0, 100),
    'wind_speed': ('weather-01', 'm/s', 0, 150),
    'rain_rate': ('weather-01', 'mm/h', 0, 1000),
    'pm2_5': ('gas-01', 'ug/m3', 0, 10000),
    'carbon_monoxide': ('gas-01', 'ppm', 0, 10000),
}


class Measurement(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, allow_inf_nan=False)
    channel: Literal['air_temperature', 'relative_humidity', 'wind_speed', 'rain_rate', 'pm2_5', 'carbon_monoxide']
    unit: str = Field(max_length=10)
    value: float
    uncertainty: float = Field(ge=0)
    calibration_ref: str = Field(pattern=r'^SYNTHETIC-[A-Za-z0-9_-]{1,40}$')
    quality: Literal['SIMULATED_OK', 'SUSPECT', 'INVALID']

    @model_validator(mode='after')
    def check_channel(self):
        _, unit, low, high = CHANNELS[self.channel]
        if self.unit != unit or not low <= self.value <= high or self.uncertainty > high-low:
            raise ValueError('Measurement unit or fixture bounds invalid')
        return self


def scientific_input_inventory(evidence):
    """Describe canonical synthetic inputs; never infer danger or calibration."""
    if not isinstance(evidence, list) or len(evidence) > 100:
        raise ValueError('Scientific input evidence limit exceeded')
    counts = {
        channel: {'unit': spec[1], 'usable_synthetic': 0, 'suspect': 0,
                  'invalid': 0, 'inactive_credential': 0}
        for channel, spec in CHANNELS.items()
    }
    identities = set()
    for row in evidence:
        key = (row['key_id'], row['sequence'])
        if key in identities or type(row['credential_active']) is not bool:
            raise ValueError('Scientific input identity invalid')
        identities.add(key)
        seen = set()
        for raw in row['measurements']:
            m = Measurement.model_validate(raw)
            if m.channel in seen or CHANNELS[m.channel][0] != row['device']:
                raise ValueError('Scientific input channel binding invalid')
            seen.add(m.channel)
            category = (
                'inactive_credential' if not row['credential_active']
                else {'SIMULATED_OK': 'usable_synthetic', 'SUSPECT': 'suspect',
                      'INVALID': 'invalid'}[m.quality]
            )
            counts[m.channel][category] += 1
    for item in counts.values():
        item['state'] = (
            'SYNTHETIC_INPUT_AVAILABLE' if item['usable_synthetic']
            else 'QUALITY_OR_CREDENTIAL_REVIEW_REQUIRED' if (
                item['suspect'] or item['invalid'] or item['inactive_credential'])
            else 'NO_EVIDENCE'
        )
    return {
        'contract': 'ARANYA-SCIENTIFIC-INPUT-INVENTORY/1',
        'channels': counts,
        'method_status': 'HOLD_NO_APPROVED_METHOD',
        'method_reference': None,
        'method_version': None,
        'scientific_validation_verified': False,
        'physical_calibration_verified': False,
        'danger_score': None,
        'operational_incident': False,
        'physical_activation_authorized': False,
        'simulated': True,
    }


# Fixed illustrative review interval inherited from historical synthetic fusion.
# This is NOT a detection threshold, measured independence or a spatial match.
TEMPORAL_REVIEW_WINDOW_SECONDS = 300
TEMPORAL_REVIEW_PAIR_LIMIT = 100

def temporal_review_context(evidence):
    """Describe close-in-time, different-role synthetic signal receipts.

    Caller must supply canonical scoped evidence assembled and verified by the
    assessment service. Current credentials and human review state are filters,
    not proof of sensor health, independent acquisition or position at event.
    All counts are exact within the bounded input; pair details are capped.
    """
    if not isinstance(evidence,list) or len(evidence)>100:
        raise ValueError('Temporal review evidence limit exceeded')
    eligible=[]; seen=set(); observations=set()
    excluded={'no_signal':0,'inactive_credential':0,'dismissed':0}
    for row in evidence:
        if not isinstance(row,dict):
            raise ValueError('Invalid temporal review row')
        key=row['key_id']; seq=row['sequence']; role=row['device']
        if (not isinstance(key,str) or not key or len(key)>100 or
                type(seq) is not int or not 1<=seq<=10000 or
                role not in ('camera-01','gas-01','weather-01') or
                type(row['credential_active']) is not bool or (key,seq) in seen):
            raise ValueError('Invalid temporal review identity')
        seen.add((key,seq))
        stamp=row['observed_at']
        if not isinstance(stamp,str) or len(stamp)>64:
            raise ValueError('Invalid temporal review timestamp')
        at=datetime.fromisoformat(stamp)
        if at.utcoffset() is None:
            raise ValueError('Timezone required')
        at=at.astimezone(timezone.utc)
        obs=row['observation']
        if obs is None:
            excluded['no_signal']+=1
            continue
        if not isinstance(obs,dict) or obs.get('review_status') not in (
                'PENDING_INDEPENDENT_REVIEW','SIMULATED_FIRE_SUPPORTED','DISMISSED'):
            raise ValueError('Invalid temporal review observation')
        oid=obs.get('observation_id')
        if (not isinstance(oid,str) or not oid or len(oid)>100 or oid in observations or
                obs.get('kind') not in ('SMOKE','FLAME','HEAT','OTHER')):
            raise ValueError('Invalid or duplicate observation')
        observations.add(oid)
        if not row['credential_active']:
            excluded['inactive_credential']+=1
        elif obs['review_status']=='DISMISSED':
            excluded['dismissed']+=1
        else:
            eligible.append((key,seq,role,at,oid))
    eligible.sort(key=lambda x:(x[0],x[1]))
    total=0; pairs=[]
    for a,b in combinations(eligible,2):
        delta=abs((a[3]-b[3]).total_seconds())
        if a[0]==b[0] or a[2]==b[2] or delta>TEMPORAL_REVIEW_WINDOW_SECONDS:
            continue
        total+=1
        if len(pairs)<TEMPORAL_REVIEW_PAIR_LIMIT:
            pairs.append({'observation_ids':[a[4],b[4]],'device_roles':[a[2],b[2]],
                          'separation_seconds':delta})
    return {'contract':'ARANYA-SYNTHETIC-TEMPORAL-REVIEW/1',
            'window_seconds':TEMPORAL_REVIEW_WINDOW_SECONDS,
            'eligible_observation_count':len(eligible),'excluded_counts':excluded,
            'pair_count':total,'pairs':pairs,'pair_details_truncated':total>len(pairs),
            'acquisition_independence_verified':False,'position_at_event_verified':False,
            'scientific_validation_verified':False,'danger_score':None,
            'operational_incident':False,'physical_activation_authorized':False,
            'simulated':True}
