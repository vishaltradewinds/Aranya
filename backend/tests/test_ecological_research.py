"""Synthetic arithmetic and exact-source evidence reference qualification."""
import json
from hashlib import sha256
import pytest
from app.ecological_research import CONTRACT, MAX_BYTES, review_fixture

A = '2026-01-01T00:00:00Z'
B = '2026-01-01T01:00:00Z'
T = '2026-01-01T00:30:00Z'


def packet(kind, data, **changes):
    return json.dumps(dict(contract=CONTRACT, site='SYN-plot', simulated=True,
                           kind=kind, input=data) | changes).encode()


def soil(**changes):
    return dict(carbon_pct=1.2, fine_earth_density_g_cm3=1.3,
                depth_cm=30, coarse_volume_fraction=.1) | changes


def row(t=A, value=2, quality='PASS'):
    return dict(start=t, quality=quality, nee=value)


def flux(rows, **changes):
    return dict(start=A, end=B, unit='umol_CO2_m-2_s-1',
                sign='positive_to_atmosphere', rows=rows) | changes


def test_soil_reference_and_source_integrity():
    raw = packet('soil_stock', soil())
    report = review_fixture(raw)
    assert report['result']['stock_tC_per_ha'] == pytest.approx(42.12)
    assert report['source_sha256'] == sha256(raw).hexdigest()
    assert report == review_fixture(raw)
    assert review_fixture(raw + b' ')['source_sha256'] != report['source_sha256']
    digest = report.pop('content_sha256')
    assert digest == sha256(json.dumps(report, sort_keys=True, separators=(',', ':'),
                                      ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()
    assert report['method_reference'] is None
    assert all(report[k] is False for k in ('verified', 'credit_eligible', 'issuance_authorized',
        'external_write', 'external_transfer_authorized', 'source_authenticated',
        'scientific_validation_verified', 'physical_activation_authorized'))


@pytest.mark.parametrize('data',[soil(carbon_pct=-1),soil(carbon_pct=True),soil(carbon_pct=float('nan')),
    soil(fine_earth_density_g_cm3=0),soil(depth_cm=0),soil(coarse_volume_fraction=1.1),
    soil(whole_core_density=1.3)])
def test_soil_invalid(data):
    with pytest.raises(ValueError):
        review_fixture(packet('soil_stock', data))


def test_flux_full_and_negative():
    full = review_fixture(packet('flux_review', flux([row(), row(T)])))['result']
    assert full['period_integral_gC_m2'] == pytest.approx(.0864792)
    assert full['coverage_fraction'] == 1
    assert review_fixture(packet('flux_review', flux([row(value=-1),row(T,-1)])))['result']['period_integral_gC_m2'] < 0
    assert not full['gap_filled'] and not full['footprint_scaled']


@pytest.mark.parametrize('rows,coverage', [([],0),([row()],.5),([row(),row(T,None,'FAIL')],.5)])
def test_partial_flux(rows,coverage):
    v=review_fixture(packet('flux_review',flux(rows)))['result']
    assert v['coverage_fraction']==coverage and v['period_integral_gC_m2'] is None
    assert v['status']=='HOLD_INCOMPLETE_COVERAGE'


@pytest.mark.parametrize('data', [flux([row(),row('2026-01-01T05:30:00+05:30')]),
    flux([row('2026-01-01T00:01:00Z')]),flux([row('2026-01-01T00:00:00')]),
    flux([row(T,2,'FAIL')]),flux([row(value=True)]),flux([row(value=float('inf'))]),
    flux([row()],unit='ppm'),flux([row()],sign='positive_uptake'),
    flux([row()],end='2026-03-01T00:00:00Z'),flux([row(B)]),flux([row()|{'site':'other'}])])
def test_flux_invalid(data):
    with pytest.raises(ValueError):
        review_fixture(packet('flux_review',data))


@pytest.mark.parametrize('raw',[b'',b' '* (MAX_BYTES+1),b'{"simulated":true,"simulated":false}',
    packet('soil_stock',soil(),simulated=False),packet('soil_stock',soil(),simulated=1),
    packet('soil_stock',soil(),site='actual-plot'),packet('soil_stock',soil(),result={'credit_eligible':True}),
    packet('methodology_screen',{}),packet('soil_stock',soil(),source_sha256='a'*64)])
def test_reject_untrusted_fixture(raw):
    with pytest.raises(ValueError):
        review_fixture(raw)
