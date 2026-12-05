"""Synthetic numerical measurement schema; not calibration or detector validation."""
from typing import Literal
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
