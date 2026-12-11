"""Vendor-neutral synthetic frame source. No physical driver or detection claim."""
from pathlib import Path
from typing import Protocol
import json
from .virtual_lab import VirtualFrame, scenario

MAX_FRAMES = 1000
MAX_BYTES = 262144


class FrameSource(Protocol):
    def read(self, run: str) -> tuple[VirtualFrame, ...]: ...


def checked_frames(run, frames):
    """Bound a batch before signing; reject mixed runs and ambiguous ordering."""
    if not isinstance(frames, (tuple, list)) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError('Invalid adapter batch size')
    result = []
    previous = 0
    for frame in frames:
        if not isinstance(frame, VirtualFrame):
            raise ValueError('Expected synthetic frame')
        frame = VirtualFrame.model_validate_json(frame.model_dump_json())
        if frame.run != run or frame.sequence <= previous:
            raise ValueError('Mixed run or invalid sequence')
        frame.observation()  # Validate supported signal/device combinations.
        previous = frame.sequence
        result.append(frame)
    return tuple(result)


class ScenarioSource:
    def read(self, run):
        return checked_frames(run, scenario(run))


class FixtureSource:
    """Read an explicit offline synthetic export, never a physical sensor stream."""
    def __init__(self, path):
        self.path = Path(path)

    def read(self, run):
        with self.path.open('rb') as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Fixture exceeds size limit')
        doc = json.loads(raw)
        if not isinstance(doc, dict) or set(doc) != {'format','frames'} or doc['format'] != 'ARANYA-SYNTHETIC-FRAMES/1':
            raise ValueError('Unsupported adapter export')
        rows = doc['frames']
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_FRAMES:
            raise ValueError('Invalid adapter batch size')
        if any(not isinstance(row,dict) or row.get('simulated') is not True for row in rows):
            raise ValueError('Explicit synthetic provenance required')
        frames = [VirtualFrame.model_validate_json(json.dumps(row)) for row in rows]
        return checked_frames(run, frames)
