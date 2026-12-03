"""ASU-01 v1.1: administrative reference counts are not equipment quantities."""

STANDARD = 'ARANYA-ASU-01/v1.1'
LEVELS = ('beat', 'subrange', 'range', 'subdivision', 'division', 'circle',
          'reserve', 'research', 'ecodevelopment')


def _count(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError('Counts must be nonnegative integers or None (unknown)')
    return value


def reference_bom(workspaces: dict, *, virtual_sets: int = 0) -> dict:
    """Count logical workspaces and independent virtual sets; never size physical assets."""
    if type(workspaces) is not dict or set(workspaces) - set(LEVELS):
        raise ValueError('Use recognized administrative workspace types only')
    if _count(virtual_sets) is None:
        raise ValueError('Virtual set count must be explicit')
    counts = {level: _count(workspaces.get(level)) for level in LEVELS}
    return {
        'standard': STANDARD,
        'mode': 'REFERENCE_PLANNING_ONLY',
        'logical_workspaces': counts,
        'known_workspace_subtotal': sum(n for n in counts.values() if n is not None),
        'unknown_workspace_types': [k for k, n in counts.items() if n is None],
        'virtual_field_sets': virtual_sets,
        'virtual_cameras': virtual_sets,
        'virtual_environment_sensors': virtual_sets,
        'virtual_weather_stations': virtual_sets,
        'virtual_edge_adapters': virtual_sets,
        'physical_field_sets_required': None,
        'new_physical_equipment_authorized': 0,
        'field_activation': 'HOLD_PENDING_EXTERNAL_QUALIFICATION',
    }


# Site engineering is independent of administrative workspace counts.
# All numeric inputs are explicit planning inputs, not certified site readings.
from math import isfinite, ceil
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

EQUIPMENT_FUNCTIONS=tuple(f'EQ{i:02d}' for i in range(1,15))


class LoadLine(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,allow_inf_nan=False)
    function: str = Field(pattern=r'^EQ(?:0[1-9]|1[0-4])$')
    quantity: int = Field(ge=0,le=10000)
    existing_quantity: int = Field(ge=0,le=10000)
    watts_per_unit: float | None = Field(default=None,ge=0,le=100000)
    hours_per_day: float | None = Field(default=None,ge=0,le=24)
    unit_cost_inr: float | None = Field(default=None,ge=0,le=1e9)
    annual_maintenance_inr_per_unit: float | None = Field(default=None,ge=0,le=1e9)

    @model_validator(mode='after')
    def counts(self):
        if self.existing_quantity>self.quantity:
            raise ValueError('Existing quantity exceeds required quantity')
        return self


class SiteDesign(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,allow_inf_nan=False)
    site_reference: str = Field(pattern=r'^VIRTUAL-[A-Za-z0-9_-]{1,80}$')
    input_basis: Literal['SYNTHETIC_SCENARIO','UNVERIFIED_PLANNING_INPUT']
    # Require explicit acknowledgement even for non-required equipment.
    equipment: list[LoadLine] = Field(max_length=14)
    conversion_efficiency: float | None = Field(default=None,gt=0,le=1)
    peak_coincidence_assessed: Literal[False] = False
    autonomy_days: float | None = Field(default=None,gt=0,le=365)
    battery_usable_fraction: float | None = Field(default=None,gt=0,le=1)
    battery_derating_fraction: float | None = Field(default=None,gt=0,le=1)
    battery_nominal_voltage_v: float | None = Field(default=None,gt=0,le=1000)
    worst_month_sun_hours: float | None = Field(default=None,gt=0,le=24)
    pv_system_efficiency: float | None = Field(default=None,gt=0,le=1)
    telemetry_events_per_day: int | None = Field(default=None,ge=0,le=10000000)
    bytes_per_event: int | None = Field(default=None,gt=0,le=10000000)
    outage_days: float | None = Field(default=None,ge=0,le=365)
    telemetry_overhead_factor: float | None = Field(default=None,ge=1,le=100)
    video_stream_count: int | None = Field(default=None,ge=0,le=1000)
    video_bitrate_kbps_per_stream: float | None = Field(default=None,gt=0,le=1000000)
    video_recording_hours_per_day: float | None = Field(default=None,gt=0,le=24)
    video_retention_days: float | None = Field(default=None,gt=0,le=3650)
    video_transmit: bool | None = None
    installation_inr: float | None = Field(default=None,ge=0,le=1e12)
    annual_connectivity_inr: float | None = Field(default=None,ge=0,le=1e12)
    annual_service_inr: float | None = Field(default=None,ge=0,le=1e12)
    annual_other_inr: float | None = Field(default=None,ge=0,le=1e12)
    analysis_years: int | None = Field(default=None,ge=1,le=30)

    @model_validator(mode='after')
    def unique_functions(self):
        ids=[x.function for x in self.equipment]
        if len(ids)!=len(set(ids)):
            raise ValueError('Duplicate equipment function')
        return self


def _all_sum(values):
    return None if any(v is None for v in values) else sum(values)


def _mul(*values):
    return None if any(v is None for v in values) else __import__('math').prod(values)


def _div(value,*denominators):
    return None if value is None or any(v is None for v in denominators) else value/__import__('math').prod(denominators)


def site_design(request: SiteDesign) -> dict:
    """Deterministic sizing and indicative BOQ; no physical asset approval.

    Decimal byte units, watts and watt-hours. Separate telemetry-only outage
    storage and video retention, not a tested combined storage capacity.
    """
    if not isinstance(request,SiteDesign):
        raise ValueError('Validated SiteDesign required')
    q=SiteDesign.model_validate_json(request.model_dump_json())
    by_id={x.function:x for x in q.equipment}
    missing=[x for x in EQUIPMENT_FUNCTIONS if x not in by_id]
    rows=[]
    for code in EQUIPMENT_FUNCTIONS:
        line=by_id.get(code)
        if line is None:
            rows.append(dict(function=code,quantity=None,existing_quantity=None,new_quantity=None,
                             daily_load_wh=None,incremental_equipment_inr=None,annual_maintenance_inr=None))
            continue
        new=line.quantity-line.existing_quantity
        rows.append(dict(function=code,quantity=line.quantity,existing_quantity=line.existing_quantity,new_quantity=new,
            daily_load_wh=0 if line.quantity==0 else _mul(line.quantity,line.watts_per_unit,line.hours_per_day),
            incremental_equipment_inr=0 if new==0 else _mul(new,line.unit_cost_inr),
            annual_maintenance_inr=0 if line.quantity==0 else _mul(line.quantity,line.annual_maintenance_inr_per_unit)))
    load=_all_sum([x['daily_load_wh'] for x in rows])
    source_wh=_div(load,q.conversion_efficiency)
    battery_usable=_mul(source_wh,q.autonomy_days)
    battery_rated=_div(battery_usable,q.battery_usable_fraction,q.battery_derating_fraction)
    pv=_div(source_wh,q.worst_month_sun_hours,q.pv_system_efficiency)
    telemetry_daily=_mul(q.telemetry_events_per_day,q.bytes_per_event,q.telemetry_overhead_factor)
    telemetry_storage=_mul(telemetry_daily,q.outage_days)
    video_daily=0 if q.video_stream_count==0 else _mul(q.video_stream_count,q.video_bitrate_kbps_per_stream,125,q.video_recording_hours_per_day,3600)
    video_storage=0 if q.video_stream_count==0 else _mul(video_daily,q.video_retention_days)
    video_tx=0 if q.video_stream_count==0 or q.video_transmit is False else video_daily if q.video_transmit is True else None
    traffic=_all_sum([telemetry_daily,video_tx])
    capex=_all_sum([_all_sum([x['incremental_equipment_inr'] for x in rows]),q.installation_inr])
    annual=_all_sum([_all_sum([x['annual_maintenance_inr'] for x in rows]),q.annual_connectivity_inr,q.annual_service_inr,q.annual_other_inr])
    horizon=_all_sum([capex,_mul(annual,q.analysis_years)])
    return {'standard':STANDARD,'mode':'SITE_PLANNING_ONLY','site_reference':q.site_reference,'input_basis':q.input_basis,
        'equipment':rows,'missing_equipment_functions':missing,'daily_load_wh':load,'daily_source_wh':source_wh,
        'battery_usable_wh':battery_usable,'battery_rated_wh':battery_rated,
        'battery_rated_ah':_div(battery_rated,q.battery_nominal_voltage_v),'pv_minimum_model_wp':pv,
        'telemetry_daily_bytes':telemetry_daily,'telemetry_outage_storage_bytes':telemetry_storage,
        'video_daily_bytes':video_daily,'video_retention_storage_bytes':video_storage,
        'combined_daily_transmitted_bytes':traffic,'average_transmitted_bps':_div(_mul(traffic,8),86400),
        'peak_link_capacity_bps':None,'peak_power_w':None,
        'incremental_capex_inr':capex,'annual_opex_inr':annual,'undiscounted_partial_lifecycle_cost_inr':horizon,
        'cost_exclusions':['replacement','inflation','taxes unless included in inputs','financing','unlisted costs'],
        'engineering_approval':False,'procurement_authorized_inr':0,'physical_activation_authorized':False,
        'field_activation':'HOLD_PENDING_EXTERNAL_QUALIFICATION'}
