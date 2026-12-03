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
