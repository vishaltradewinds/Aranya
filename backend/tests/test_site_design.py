"""Site planning arithmetic and fail-closed qualification boundaries."""
import pytest
from app.hierarchy_bom import SiteDesign,site_design,EQUIPMENT_FUNCTIONS


def inputs():
    lines=[dict(function=k,quantity=0,existing_quantity=0) for k in EQUIPMENT_FUNCTIONS]
    lines[0]=dict(function='EQ01',quantity=2,existing_quantity=1,watts_per_unit=10.0,
        hours_per_day=12.0,unit_cost_inr=1000.0,annual_maintenance_inr_per_unit=100.0)
    return dict(site_reference='VIRTUAL-PLAN',input_basis='SYNTHETIC_SCENARIO',equipment=lines,
        conversion_efficiency=0.8,autonomy_days=2.0,battery_usable_fraction=0.5,
        battery_derating_fraction=0.8,battery_nominal_voltage_v=12.0,worst_month_sun_hours=4.0,
        pv_system_efficiency=0.75,telemetry_events_per_day=1000,bytes_per_event=1000,
        telemetry_overhead_factor=2.0,outage_days=3.0,video_stream_count=0,
        installation_inr=500.0,annual_connectivity_inr=1200.0,annual_service_inr=0.0,
        annual_other_inr=0.0,analysis_years=3)


def test_explicit_scenario_arithmetic():
    result=site_design(SiteDesign.model_validate(inputs()))
    assert result['daily_load_wh']==240
    assert result['daily_source_wh']==300
    assert result['battery_usable_wh']==600
    assert result['battery_rated_wh']==1500
    assert result['battery_rated_ah']==125
    assert result['pv_minimum_model_wp']==100
    assert result['telemetry_outage_storage_bytes']==6000000
    assert result['video_retention_storage_bytes']==0
    assert result['average_transmitted_bps']==pytest.approx(2000000*8/86400)
    assert result['incremental_capex_inr']==1500
    assert result['annual_opex_inr']==1400
    assert result['undiscounted_partial_lifecycle_cost_inr']==5700
    assert result['peak_power_w'] is None and result['peak_link_capacity_bps'] is None
    assert result['engineering_approval'] is False and result['procurement_authorized_inr']==0
    assert result['physical_activation_authorized'] is False


def test_unknown_equipment_never_becomes_zero():
    data=inputs();data['equipment'].pop()
    result=site_design(SiteDesign.model_validate(data))
    assert result['missing_equipment_functions']==['EQ14']
    for key in ('daily_load_wh','daily_source_wh','battery_rated_wh','pv_minimum_model_wp','incremental_capex_inr','annual_opex_inr'):
        assert result[key] is None
    assert result['equipment'][-1]['quantity'] is None


def test_missing_price_preserves_energy_calculation():
    data=inputs();data['equipment'][0]['unit_cost_inr']=None
    result=site_design(SiteDesign.model_validate(data))
    assert result['daily_load_wh']==240 and result['incremental_capex_inr'] is None


def test_video_retention_and_transmission_independent():
    data=inputs();data.update(video_stream_count=1,video_bitrate_kbps_per_stream=1000.0,
        video_recording_hours_per_day=2.0,video_retention_days=3.0,video_transmit=False)
    result=site_design(SiteDesign.model_validate(data))
    assert result['video_daily_bytes']==900000000
    assert result['video_retention_storage_bytes']==2700000000
    assert result['combined_daily_transmitted_bytes']==2000000
    data['video_transmit']=True
    assert site_design(SiteDesign.model_validate(data))['combined_daily_transmitted_bytes']==902000000
    data['video_transmit']=None
    assert site_design(SiteDesign.model_validate(data))['combined_daily_transmitted_bytes'] is None


@pytest.mark.parametrize('field,value',[('conversion_efficiency',0),('battery_usable_fraction',1e-300),
    ('worst_month_sun_hours',0),('analysis_years',True),('video_stream_count',-1),
    ('site_reference','actual-site'),('peak_coincidence_assessed',True),('annual_service_inr',float('inf'))])
def test_invalid_inputs(field,value):
    data=inputs();data[field]=value
    with pytest.raises(ValueError): SiteDesign.model_validate(data)


def test_duplicate_and_invalid_quantity():
    data=inputs();data['equipment'][-1]=data['equipment'][0].copy()
    with pytest.raises(ValueError): SiteDesign.model_validate(data)
    data=inputs();data['equipment'][0]['existing_quantity']=3
    with pytest.raises(ValueError): SiteDesign.model_validate(data)
