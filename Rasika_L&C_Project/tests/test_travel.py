import unittest
from datetime import datetime
from math import ceil

from cargomatch.services.travel import distance_km, speed_kmh, travel_minutes
from config import DETOUR_LIMIT_KM, NORMAL_SPEED_KMH, PEAK_SPEED_KMH, ROAD_FACTOR


class TravelTest(unittest.TestCase):
    def test_same_location_has_zero_distance_and_travel(self) -> None:
        depart_at = datetime(2026, 12, 28, 13, 0)

        self.assertEqual(distance_km("Mumbai", "Mumbai"), 0)
        self.assertEqual(travel_minutes("Mumbai", "Mumbai", depart_at), 0)

    def test_uses_peak_speed_during_peak_hours(self) -> None:
        self.assertEqual(speed_kmh(datetime(2026, 12, 28, 8, 30)), PEAK_SPEED_KMH)
        self.assertEqual(speed_kmh(datetime(2026, 12, 28, 18, 0)), PEAK_SPEED_KMH)

    def test_uses_normal_speed_outside_peak_hours(self) -> None:
        self.assertEqual(speed_kmh(datetime(2026, 12, 28, 13, 0)), NORMAL_SPEED_KMH)

    def test_travel_minutes_use_road_factor_and_hourly_speed(self) -> None:
        depart_at = datetime(2026, 12, 28, 13, 0)
        road_km = distance_km("Mumbai", "Mumbai Outskirts") * ROAD_FACTOR
        expected = ceil(road_km / NORMAL_SPEED_KMH * 60)

        self.assertEqual(travel_minutes("Mumbai", "Mumbai Outskirts", depart_at), expected)

    def test_peak_hour_travel_takes_longer_than_normal_hour(self) -> None:
        normal = travel_minutes("Mumbai", "Mumbai Outskirts", datetime(2026, 12, 28, 13, 0))
        peak = travel_minutes("Mumbai", "Mumbai Outskirts", datetime(2026, 12, 28, 18, 0))

        self.assertGreater(peak, normal)

    def test_outskirts_are_inside_the_detour_limit_and_far_pickup_is_not(self) -> None:
        self.assertLessEqual(distance_km("Mumbai", "Mumbai Outskirts"), DETOUR_LIMIT_KM)
        self.assertGreater(distance_km("Mumbai", "Mumbai Far"), DETOUR_LIMIT_KM)
        self.assertGreater(distance_km("Mumbai", "Pune"), DETOUR_LIMIT_KM)

    def test_chennai_outskirts_are_near_chennai(self) -> None:
        self.assertLessEqual(distance_km("Chennai", "Chennai Outskirts"), DETOUR_LIMIT_KM)
        self.assertGreater(distance_km("Chennai", "Bengaluru"), DETOUR_LIMIT_KM)


if __name__ == "__main__":
    unittest.main()
