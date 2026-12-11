import unittest
from app.module_bom import virtual_bom


class TestModuleBOM(unittest.TestCase):
    def test_three_reserve_baseline(self):
        b = virtual_bom([[1], [1], [1]])
        self.assertEqual(b['field_sets'], 3)
        self.assertEqual(b['synthetic_beats'], 15)
        self.assertEqual(b['synthetic_role_accounts'], 18)
        self.assertEqual(b['baseline_scenarios'], 30)
        self.assertEqual(b['virtual_cameras'], 3)

    def test_expansion(self):
        b = virtual_bom([[5], [5], [5]])
        self.assertEqual(b['field_sets'], 15)
        self.assertEqual(b['logical_range_gateways'], 3)
        self.assertEqual(b['shared_lab_databases'], 1)
        self.assertEqual(b['new_physical_equipment'], 0)

    def test_uneven_ranges(self):
        b = virtual_bom([[1, 4], [2]])
        self.assertEqual(b['field_sets'], 7)
        self.assertEqual(b['synthetic_ranges'], 3)
        self.assertEqual(b['reserve_profiles'], 2)
        self.assertEqual(b['synthetic_beats'], 15)

    def test_invalid_inputs(self):
        for bad in ([], [[]], [[0]], [[-1]], [[6]], [[True]], [[1.5]], [[None]], [[1]] * 51, [[1] * 101], '1'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    virtual_bom(bad)

    def test_invariants(self):
        for n in range(1, 6):
            b = virtual_bom([[n], [n]])
            for key in ('virtual_cameras', 'virtual_environment_sensors', 'virtual_weather_stations', 'virtual_edge_adapters'):
                self.assertEqual(b[key], b['field_sets'])
            self.assertEqual(b['planned_additional_procurement_inr'], 0)
            self.assertEqual(b['shared_lab_applications'], 1)
            self.assertEqual(b['mode'], 'SIMULATION_ONLY')


if __name__ == '__main__':
    unittest.main()
