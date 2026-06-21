import unittest
from coldchain.models import TempZone, zones_compatible, all_zones_compatible, zone_temp_deviation


class TestTempZoneCompat(unittest.TestCase):
    def test_same_zone_always_compatible(self):
        for z in TempZone:
            self.assertTrue(zones_compatible(z, z))

    def test_frozen_chilled_compatible(self):
        self.assertTrue(zones_compatible(TempZone.FROZEN, TempZone.CHILLED))
        self.assertTrue(zones_compatible(TempZone.CHILLED, TempZone.FROZEN))

    def test_chilled_ambient_compatible(self):
        self.assertTrue(zones_compatible(TempZone.CHILLED, TempZone.AMBIENT))
        self.assertTrue(zones_compatible(TempZone.AMBIENT, TempZone.CHILLED))

    def test_frozen_ambient_incompatible(self):
        self.assertFalse(zones_compatible(TempZone.FROZEN, TempZone.AMBIENT))
        self.assertFalse(zones_compatible(TempZone.AMBIENT, TempZone.FROZEN))

    def test_all_zones_compatible_homogeneous(self):
        self.assertTrue(all_zones_compatible([TempZone.FROZEN, TempZone.FROZEN]))
        self.assertTrue(all_zones_compatible([TempZone.CHILLED, TempZone.CHILLED]))

    def test_all_zones_compatible_mixed_ok(self):
        self.assertTrue(all_zones_compatible([TempZone.FROZEN, TempZone.CHILLED]))
        self.assertTrue(all_zones_compatible([TempZone.CHILLED, TempZone.AMBIENT]))

    def test_all_zones_compatible_mixed_bad(self):
        self.assertFalse(all_zones_compatible([TempZone.FROZEN, TempZone.AMBIENT]))
        self.assertFalse(all_zones_compatible([TempZone.FROZEN, TempZone.CHILLED, TempZone.AMBIENT]))

    def test_all_zones_compatible_empty(self):
        self.assertTrue(all_zones_compatible([]))

    def test_zone_temp_deviation(self):
        self.assertEqual(zone_temp_deviation(TempZone.FROZEN, TempZone.CHILLED), 22)
        self.assertEqual(zone_temp_deviation(TempZone.CHILLED, TempZone.AMBIENT), 16)
        self.assertEqual(zone_temp_deviation(TempZone.FROZEN, TempZone.AMBIENT), 38)
        self.assertEqual(zone_temp_deviation(TempZone.FROZEN, TempZone.FROZEN), 0)


if __name__ == "__main__":
    unittest.main()
