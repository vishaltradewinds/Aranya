"""Bounded synthetic ecological arithmetic, never an approved MRV method.

Internal pure research contract. No route, persistence, source authentication,
external transmission, credit quantity, issuance or statutory authority.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import re

CONTRACT = 'ARANYA-SYNTHETIC-ECOLOGY-REVIEW/1'
MAX_BYTES = 512 * 1024
MAX_INTERVALS = 1488  # 31 days; computational bound, not a scientific standard.
STEP = timedelta(minutes=30)


def _number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
        raise ValueError('Invalid bounded research number')
    return value


def _keys(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError('Unexpected research fields')


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('Duplicate JSON field')
        out[key] = value
    return out


def _constant(_):
    raise ValueError('Nonfinite JSON constant')


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def _utc(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('Invalid timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('Explicit timezone required')
    return parsed.astimezone(timezone.utc)


def _soil(data):
    _keys(data, ('carbon_pct', 'fine_earth_density_g_cm3', 'depth_cm', 'coarse_volume_fraction'))
    carbon = _number(data['carbon_pct'], 0, 100)
    density = _number(data['fine_earth_density_g_cm3'], 0, 1000000)
    depth = _number(data['depth_cm'], 0, 1000000)
    coarse = _number(data['coarse_volume_fraction'], 0, 1)
    if density <= 0 or depth <= 0:
        raise ValueError('Positive fine-earth density and depth required')
    return {'basis': 'FIXED_DEPTH_FINE_EARTH_DENSITY',
            'stock_tC_per_ha': carbon * density * depth * (1 - coarse),
            'stock_change_calculated': False, 'equivalent_soil_mass_applied': False,
            'uncertainty_established': False}


def _flux(data):
    _keys(data, ('start', 'end', 'unit', 'sign', 'rows'))
    if data['unit'] != 'umol_CO2_m-2_s-1' or data['sign'] != 'positive_to_atmosphere':
        raise ValueError('Unexpected NEE unit or sign convention')
    start, end = _utc(data['start']), _utc(data['end'])
    if end <= start or (end - start) % STEP or start.minute % 30 or start.second or start.microsecond:
        raise ValueError('Invalid half-hour interval scope')
    expected = (end - start) // STEP
    rows = data['rows']
    if not 1 <= expected <= MAX_INTERVALS or not isinstance(rows, list) or len(rows) > expected:
        raise ValueError('Research interval limit exceeded')
    by_time = {}
    for row in rows:
        _keys(row, ('start', 'quality', 'nee'))
        at = _utc(row['start'])
        if not start <= at < end or (at - start) % STEP or at in by_time:
            raise ValueError('Duplicate or out-of-scope interval')
        if row['quality'] == 'PASS':
            value = _number(row['nee'], -1000000, 1000000)
        elif row['quality'] in ('FAIL', 'MISSING') and row['nee'] is None:
            value = None
        else:
            raise ValueError('Invalid quality/value combination')
        by_time[at] = value
    accepted = [value for _, value in sorted(by_time.items()) if value is not None]
    integral = math.fsum(accepted) * 1800 * 12.011 / 1000000 if accepted else None
    complete = len(accepted) == expected
    return {'basis': 'SUPPLIED_HALF_HOUR_NEE', 'start_utc': start.isoformat(),
            'end_utc': end.isoformat(), 'unit': data['unit'], 'sign': data['sign'],
            'expected_intervals': expected, 'accepted_intervals': len(accepted),
            'missing_or_rejected': expected - len(accepted),
            'coverage_fraction': len(accepted) / expected,
            'observed_interval_gC_m2': integral,
            'period_integral_gC_m2': integral if complete else None,
            'status': 'SYNTHETIC_ARITHMETIC_COMPLETE' if complete else 'HOLD_INCOMPLETE_COVERAGE',
            'gap_filled': False, 'footprint_scaled': False,
            'uncertainty_established': False}


def review_fixture(raw):
    """Compute from exact bounded fixture bytes, not a caller-supplied result.

    Hashes are content references, not source authentication or custody proof.
    A synthetic prefix is only a format gate: callers must never send real data.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('Invalid fixture bytes')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_constant)
        _keys(data, ('contract', 'site', 'simulated', 'kind', 'input'))
        if (data['contract'] != CONTRACT or data['simulated'] is not True
                or not isinstance(data['site'], str)
                or not re.fullmatch(r'SYN-[A-Za-z0-9_-]{1,40}', data['site'])):
            raise ValueError('Only synthetic research fixtures accepted')
        kind = data['kind']
        if kind == 'soil_stock':
            result = _soil(data['input'])
        elif kind == 'flux_review':
            result = _flux(data['input'])
        else:
            raise ValueError('Unsupported research kind')
        packet = {'contract': CONTRACT, 'site': data['site'], 'kind': kind,
                  'source_sha256': sha256(raw).hexdigest(), 'result': result,
                  'source_basis': 'UNVERIFIED_SYNTHETIC_FIXTURE',
                  'status': 'RESEARCH_ONLY', 'method_status': 'HOLD_NO_APPROVED_METHOD',
                  'method_reference': None, 'simulated': True,
                  'source_authenticated': False, 'verified': False,
                  'scientific_validation_verified': False, 'credit_eligible': False,
                  'issuance_authorized': False, 'external_write': False,
                  'external_transfer_authorized': False, 'physical_activation_authorized': False}
        return {**packet, 'content_sha256': sha256(_canonical(packet)).hexdigest()}
    except (UnicodeError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError('Invalid ecological fixture') from exc


def demo_fixture(name):
    """Server-owned fictional bytes; no caller-supplied measurements."""
    if name == 'soil-stock':
        kind = 'soil_stock'
        inputs = dict(carbon_pct=1.2, fine_earth_density_g_cm3=1.3,
                      depth_cm=30, coarse_volume_fraction=.1)
    elif name in ('flux-complete', 'flux-incomplete'):
        kind = 'flux_review'
        rows = [dict(start='2026-01-01T00:00:00Z', quality='PASS', nee=2)]
        rows.append(dict(start='2026-01-01T00:30:00Z',
                         quality='PASS' if name=='flux-complete' else 'MISSING',
                         nee=2 if name=='flux-complete' else None))
        inputs = dict(start='2026-01-01T00:00:00Z', end='2026-01-01T01:00:00Z',
                      unit='umol_CO2_m-2_s-1', sign='positive_to_atmosphere', rows=rows)
    else:
        raise ValueError('Unknown fictional ecological fixture')
    return _canonical(dict(contract=CONTRACT, site='SYN-ecology-demo',
                           simulated=True, kind=kind, input=inputs))
