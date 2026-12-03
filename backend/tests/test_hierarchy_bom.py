import unittest
from app.hierarchy_bom import reference_bom


class TestHierarchyBOM(unittest.TestCase):
    def test_pench_core_reference(self):
        b = reference_bom({'beat': 46, 'subrange': 12, 'range': 3, 'reserve': 1}, virtual_sets=1)
        self.assertEqual(b['known_workspace_subtotal'], 62)
        self.assertEqual(b['virtual_cameras'], 1)
        self.assertIsNone(b['physical_field_sets_required'])

    def test_kanha_reference(self):
        b = reference_bom({'beat': 182, 'subrange': 44, 'range': 13, 'subdivision': 5,
                           'division': 2, 'reserve': 1, 'research': 1})
        self.assertEqual(b['known_workspace_subtotal'], 248)
        self.assertEqual(b['virtual_field_sets'], 0)

    def test_zero_one_many_independent(self):
        for n in (0, 1, 9):
            with self.subTest(n=n):
                b = reference_bom({'beat': 2}, virtual_sets=n)
                self.assertEqual(b['logical_workspaces']['beat'], 2)
                self.assertEqual(b['virtual_edge_adapters'], n)
                self.assertIsNone(b['physical_field_sets_required'])

    def test_unknown_distinct_from_zero(self):
        b = reference_bom({'beat': None, 'subrange': 0})
        self.assertIn('beat', b['unknown_workspace_types'])
        self.assertNotIn('subrange', b['unknown_workspace_types'])
        self.assertIsNone(b['logical_workspaces']['range'])

    def test_reject_invalid_counts(self):
        for n in (-1, True, 1.5, '4'):
            with self.subTest(n=n):
                with self.assertRaises(ValueError):
                    reference_bom({'beat': n})
                with self.assertRaises(ValueError):
                    reference_bom({}, virtual_sets=n)
        with self.assertRaises(ValueError):
            reference_bom({}, virtual_sets=None)

    def test_reject_unrecognized_level(self):
        with self.assertRaises(ValueError):
            reference_bom({'monitoring_site': 4})

    def test_no_approval_from_quantities(self):
        b = reference_bom({'beat': 100000}, virtual_sets=100000)
        self.assertEqual(b['new_physical_equipment_authorized'], 0)
        self.assertEqual(b['field_activation'], 'HOLD_PENDING_EXTERNAL_QUALIFICATION')


if __name__ == '__main__':
    unittest.main()
