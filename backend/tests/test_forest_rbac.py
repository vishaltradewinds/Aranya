from enum import Enum
import unittest
from app.forest_rbac import FOREST_ROLE_ACTIONS, role_permits

ROLES = ('FOREST_FIELD', 'FOREST_CONTROL_ROOM', 'FOREST_SUPERVISOR',
         'FOREST_HEADQUARTERS', 'FOREST_IT', 'FOREST_SCIENCE', 'ADMIN',
         'GOVERNMENT', 'COMPLIANCE', 'PRODUCER', 'UNKNOWN')
EXPECTED = {
    'observation:submit': (0, 1, 2),
    'telemetry:submit': (0, 1, 2),
    'wildfire:review': (1, 2),
    'wildfire:incident-open-test': (2,),
    'wildfire:response-assign-test': (1,2),
    'wildfire:response-execute-test': (0,),
    'wildfire:incident-close-test': (2,),
    'wildfire:recovery-assess-test': (5,),
    'dossier:submit': (0, 1, 2),
    'dossier:review': (2, 3),
    'device:provision': (4,),
    'device:approve-test': (2,),
    'device:revoke-test': (2, 4),
    'device:health:read': (0, 1, 2, 4),
    'measurement:read': (0, 1, 2, 5),
    'spatial:read': (0, 1, 2, 3, 4, 5),
    'gateway:register-test': (4,),
    'gateway:approve-test': (2,),
    'gateway:revoke-test': (2,4),
    'gateway:diagnostic-submit': (0,1,2),
    'gateway:diagnostic-read': (0,1,2,4),
    'device:activate': (),
    'statutory:approve': (),
}


class TestForestRBAC(unittest.TestCase):
    def test_complete_matrix(self):
        self.assertEqual(set(EXPECTED), set(FOREST_ROLE_ACTIONS))
        for action, indices in EXPECTED.items():
            for i, role in enumerate(ROLES):
                with self.subTest(action=action, role=role):
                    self.assertEqual(role_permits(role, action), i in indices)

    def test_enum_role(self):
        class Role(str, Enum):
            FIELD = 'FOREST_FIELD'
            ADMIN = 'ADMIN'
        self.assertTrue(role_permits(Role.FIELD, 'telemetry:submit'))
        self.assertFalse(role_permits(Role.ADMIN, 'telemetry:submit'))

    def test_unknown_actions(self):
        for role in ROLES:
            self.assertFalse(role_permits(role, '*'))
            self.assertFalse(role_permits(role, 'unknown'))

    def test_malformed_inputs(self):
        for role in (None, [], {}, 0, True, ' FOREST_FIELD', 'forest_field'):
            self.assertFalse(role_permits(role, 'dossier:submit'))
        for action in (None, [], {}, 0):
            self.assertFalse(role_permits('FOREST_FIELD', action))

    def test_immutable_matrix(self):
        with self.assertRaises(TypeError):
            FOREST_ROLE_ACTIONS['device:activate'] = frozenset(ROLES)
        with self.assertRaises(AttributeError):
            FOREST_ROLE_ACTIONS['dossier:submit'].add('ADMIN')
