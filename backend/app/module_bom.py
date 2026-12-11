"""ARANYA ASU-01 v1.0: virtual pilot planning quantities, not field coverage."""

STANDARD = 'ARANYA-ASU-01/v1.0'


def virtual_bom(reserve_ranges: list[list[int]]) -> dict:
    """Each reserve contains range set counts (1–5 per synthetic range)."""
    if type(reserve_ranges) is not list or not 1 <= len(reserve_ranges) <= 50:
        raise ValueError('Provide 1–50 synthetic reserve profiles')
    for ranges in reserve_ranges:
        if type(ranges) is not list or not 1 <= len(ranges) <= 100:
            raise ValueError('Provide 1–100 synthetic ranges per reserve')
        if any(type(n) is not int or not 1 <= n <= 5 for n in ranges):
            raise ValueError('Each synthetic range has 1–5 sets on distinct beats')
    reserves = len(reserve_ranges)
    ranges = sum(map(len, reserve_ranges))
    sets = sum(sum(r) for r in reserve_ranges)
    return {
        'standard': STANDARD,
        'mode': 'SIMULATION_ONLY',
        'field_sets': sets,
        'virtual_cameras': sets,
        'virtual_environment_sensors': sets,
        'virtual_weather_stations': sets,
        'virtual_edge_adapters': sets,
        'logical_range_gateways': ranges,
        'synthetic_ranges': ranges,
        'synthetic_beats': 5 * ranges,
        'reserve_profiles': reserves,
        'synthetic_role_accounts': 6 * reserves,
        'baseline_scenarios': 10 * reserves,
        'logical_reserve_workspaces': reserves,
        'shared_lab_applications': 1,
        'shared_lab_databases': 1,
        'existing_lab_pcs': 1,
        'existing_lab_phones': 1,
        'new_physical_equipment': 0,
        'planned_additional_procurement_inr': 0,
    }
