"""Deterministic virtual devices. No network, real sensors or detection claims."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator, model_serializer
from .sensor_measurement import Measurement, CHANNELS


class SyntheticRegisterEvidence(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)
    profile: Literal['SYNTHETIC-WX-1', 'SYNTHETIC-AIR-1']
    registers: tuple[int, ...] = Field(min_length=2, max_length=4)
    quality: Literal['SIMULATED_OK', 'SUSPECT', 'INVALID']


class InfrastructureDiagnostics(BaseModel):
    """Fixture-only gateway diagnostic contract; no physical qualification."""
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, allow_inf_nan=False)
    profile: Literal['SYNTHETIC-INFRA-1']
    quality: Literal['SIMULATED_OK','SUSPECT','INVALID']
    supply_voltage_v: float | None = Field(default=None,ge=0,le=1000)
    battery_charge_percent: float | None = Field(default=None,ge=0,le=100)
    solar_input_w: float | None = Field(default=None,ge=0,le=10000)
    link_state: Literal['CONNECTED','DISCONNECTED','UNKNOWN'] = 'UNKNOWN'
    signal_strength_dbm: float | None = Field(default=None,ge=-200,le=0)
    storage_free_percent: float | None = Field(default=None,ge=0,le=100)
    queue_pending: int | None = Field(default=None,ge=0,le=10000)
    queue_blocked: int | None = Field(default=None,ge=0,le=10000)

    @model_validator(mode='after')
    def validate_diagnostics(self):
        if self.queue_blocked is not None and (self.queue_pending is None or self.queue_blocked>self.queue_pending):
            raise ValueError('Invalid queue diagnostic counts')
        if self.signal_strength_dbm is not None and self.link_state!='CONNECTED':
            raise ValueError('Signal measurement requires explicit connected fixture')
        return self


class VirtualFrame(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)
    run: str = Field(pattern=r'^[a-z0-9-]{1,20}$')
    device: Literal['camera-01', 'gas-01', 'weather-01']
    sequence: int = Field(ge=1, le=10000)
    observed_at: AwareDatetime
    signal: Literal['NORMAL', 'SMOKE', 'HEAT']
    simulated: Literal[True] = True

    measurements: tuple[Measurement, ...] | None = Field(default=None, min_length=1, max_length=4)

    register_evidence: SyntheticRegisterEvidence | None = None
    infrastructure_diagnostics: InfrastructureDiagnostics | None = None

    @model_validator(mode='after')
    def check_measurements(self):
        if self.infrastructure_diagnostics is not None and (self.device!='weather-01' or self.signal!='NORMAL' or self.measurements is not None or self.register_evidence is not None):
            raise ValueError('Infrastructure diagnostics require an isolated synthetic gateway proxy frame')
        if self.measurements is not None:
            channels = [m.channel for m in self.measurements]
            if self.signal != 'NORMAL' or len(channels) != len(set(channels)) or any(CHANNELS[ch][0] != self.device for ch in channels):
                raise ValueError('Numeric frames require distinct device channels and no injected fire signal')
        if self.register_evidence is not None:
            from .register_adapter import decode_registers
            raw = self.register_evidence
            device, measurements = decode_registers(raw.profile, raw.registers, raw.quality)
            if self.device != device or self.measurements != measurements or self.signal != 'NORMAL':
                raise ValueError('Raw register evidence does not match canonical measurements')
        return self

    @model_serializer(mode='wrap')
    def serialize_frame(self, handler):
        data = handler(self)
        # Preserve original canonical signed bytes for historical fixture frames.
        if self.measurements is None:
            data.pop('measurements', None)
        if self.register_evidence is None:
            data.pop('register_evidence', None)
        if self.infrastructure_diagnostics is None:
            data.pop('infrastructure_diagnostics', None)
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
