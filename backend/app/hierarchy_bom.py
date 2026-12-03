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
