"""Read-only mapping of synthetic 16-bit register exports; no bus I/O."""
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from .edge_adapter import checked_frames
from .sensor_measurement import Measurement, CHANNELS
from .virtual_lab import VirtualFrame, SyntheticRegisterEvidence


@dataclass(frozen=True)
class ChannelMap:
    channel: str
    offset: int
    signed: bool
    scale: float
    uncertainty: float


# Invented fixture profiles, never an OEM address map or calibration certificate.
PROFILES = MappingProxyType({
    'SYNTHETIC-WX-1': ('weather-01', (ChannelMap('air_temperature',0,True,0.1,0.4),
        ChannelMap('relative_humidity',1,False,0.1,2.0),ChannelMap('wind_speed',2,False,0.01,0.1),
        ChannelMap('rain_rate',3,False,0.1,0.2))),
    'SYNTHETIC-AIR-1': ('gas-01', (ChannelMap('pm2_5',0,False,0.1,1.0),
        ChannelMap('carbon_monoxide',1,False,0.1,0.2))),
})


def decode_registers(profile, registers, quality):
    """Pure bounded decode against a fixed synthetic mapping, no physical I/O."""
    if profile not in PROFILES:
        raise ValueError('Unknown synthetic register profile')
    device, channels = PROFILES[profile]
    if not isinstance(registers,(list,tuple)) or len(registers)!=len(channels) or any(type(x) is not int or not 0<=x<=65535 for x in registers):
        raise ValueError('Invalid 16-bit register export')
    measurements=[]
    for mapping in channels:
        raw=registers[mapping.offset]
        if mapping.signed and raw>=32768: raw-=65536
        measurements.append(Measurement(channel=mapping.channel,unit=CHANNELS[mapping.channel][1],
            value=round(raw*mapping.scale,6),uncertainty=mapping.uncertainty,calibration_ref=profile,quality=quality))
    return device, tuple(measurements)


class RegisterSource:
    def __init__(self, *, profile, registers, run, sequence, observed_at, quality, include_source=False):
        if type(include_source) is not bool:
            raise ValueError('Explicit source evidence option required')
        device, measurements = decode_registers(profile, registers, quality)
        if not isinstance(observed_at,datetime) or observed_at.utcoffset() is None:
            raise ValueError('Explicit aware observation timestamp required')
        evidence = SyntheticRegisterEvidence(profile=profile, registers=tuple(registers), quality=quality) if include_source else None
        self.frame=VirtualFrame(run=run,device=device,sequence=sequence,observed_at=observed_at,
                                signal='NORMAL',measurements=measurements,register_evidence=evidence)

    def read(self,run):
        return checked_frames(run,(self.frame,))
