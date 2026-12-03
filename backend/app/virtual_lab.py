"""Deterministic virtual devices. No network, real sensors or detection claims."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator, model_serializer
from .sensor_measurement import Measurement, CHANNELS


class VirtualFrame(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)
    run: str = Field(pattern=r'^[a-z0-9-]{1,20}$')
    device: Literal['camera-01', 'gas-01', 'weather-01']
    sequence: int = Field(ge=1, le=10000)
    observed_at: AwareDatetime
    signal: Literal['NORMAL', 'SMOKE', 'HEAT']
    simulated: Literal[True] = True

    measurements: tuple[Measurement, ...] | None = Field(default=None, min_length=1, max_length=4)

    @model_validator(mode='after')
    def check_measurements(self):
        if self.measurements is not None:
            channels = [m.channel for m in self.measurements]
            if self.signal != 'NORMAL' or len(channels) != len(set(channels)) or any(CHANNELS[ch][0] != self.device for ch in channels):
                raise ValueError('Numeric frames require distinct device channels and no injected fire signal')
        return self

    @model_serializer(mode='wrap')
    def serialize_frame(self, handler):
        data = handler(self)
        # Preserve original canonical signed bytes for historical fixture frames.
        if self.measurements is None:
            data.pop('measurements', None)
        return data

    def observation(self):
        # Signals are injected fixture labels, not scientific detection results.
        if self.signal == 'NORMAL' or self.device == 'weather-01':
            return None
        if self.device == 'gas-01' and self.signal != 'SMOKE':
            raise ValueError('Unsupported simulated gas sensor signal')
        return {
            'client_event_id': f'lab:{self.run}:{self.device}:{self.sequence}',
            'kind': self.signal,
            'observed_at': self.observed_at.astimezone(timezone.utc).isoformat(),
            'note': f'SYNTHETIC fixture signal from {self.device}; no physical detection',
            'simulated': True,
        }


def scenario(run: str) -> tuple[VirtualFrame, ...]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [('camera-01', 'NORMAL'), ('weather-01', 'HEAT'),
            ('gas-01', 'SMOKE'), ('camera-01', 'SMOKE'), ('camera-01', 'HEAT')]
    return tuple(VirtualFrame(run=run, device=device, sequence=i,
                             observed_at=start + timedelta(seconds=i), signal=signal)
                 for i, (device, signal) in enumerate(rows, 1))
