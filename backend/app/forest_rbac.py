"""Forest action RBAC. A permitted role is necessary, never sufficient.

Existing routes must independently revalidate the current DB identity, explicit
unit/action grant, resource scope and simulation configuration. No role grants
statutory authority, provisioning authority or physical activation.
"""
from types import MappingProxyType

_FIELD = frozenset({'FOREST_FIELD', 'FOREST_CONTROL_ROOM', 'FOREST_SUPERVISOR'})
_REVIEW = frozenset({'FOREST_CONTROL_ROOM', 'FOREST_SUPERVISOR'})
_DOSSIER_REVIEW = frozenset({'FOREST_HEADQUARTERS', 'FOREST_SUPERVISOR'})
FOREST_ROLE_ACTIONS = MappingProxyType({
    'observation:submit': _FIELD,
    'telemetry:submit': _FIELD,
    'wildfire:review': _REVIEW,
    'wildfire:incident-open-test': frozenset({'FOREST_SUPERVISOR'}),
    'wildfire:response-assign-test': frozenset({'FOREST_CONTROL_ROOM','FOREST_SUPERVISOR'}),
    'wildfire:response-execute-test': frozenset({'FOREST_FIELD'}),
    'wildfire:incident-close-test': frozenset({'FOREST_SUPERVISOR'}),
    'wildfire:recovery-assess-test': frozenset({'FOREST_SCIENCE'}),
    'dossier:submit': _FIELD,
    'dossier:review': _DOSSIER_REVIEW,
    'device:provision': frozenset({'FOREST_IT'}),
    'device:approve-test': frozenset({'FOREST_SUPERVISOR'}),
    'device:revoke-test': frozenset({'FOREST_IT', 'FOREST_SUPERVISOR'}),
    'device:health:read': _FIELD | frozenset({'FOREST_IT'}),
    'measurement:read': _FIELD | frozenset({'FOREST_SCIENCE'}),
    'spatial:read': _FIELD | frozenset({'FOREST_IT', 'FOREST_SCIENCE', 'FOREST_HEADQUARTERS'}),
    'gateway:register-test': frozenset({'FOREST_IT'}),
    'gateway:approve-test': frozenset({'FOREST_SUPERVISOR'}),
    'gateway:revoke-test': frozenset({'FOREST_IT','FOREST_SUPERVISOR'}),
    'gateway:diagnostic-submit': _FIELD,
    'gateway:diagnostic-read': _FIELD | frozenset({'FOREST_IT'}),
    'device:activate': frozenset(),
    'statutory:approve': frozenset(),
})


def role_permits(role, action: str) -> bool:
    """Default deny, including unknown actions and legacy ADMIN."""
    value = getattr(role, 'value', role)
    return isinstance(value, str) and isinstance(action, str) and value in FOREST_ROLE_ACTIONS.get(action, ())
