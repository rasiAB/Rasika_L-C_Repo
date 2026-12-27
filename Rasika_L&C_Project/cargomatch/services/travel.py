from datetime import datetime
from math import asin, ceil, cos, radians, sin, sqrt

from config import (
    EARTH_RADIUS_KM,
    NORMAL_SPEED_KMH,
    PEAK_HOURS,
    PEAK_SPEED_KMH,
    ROAD_FACTOR,
    find_location,
)


def distance_km(origin_name: str, destination_name: str) -> float:
    origin = find_location(origin_name)
    destination = find_location(destination_name)
    lat1 = radians(origin.latitude)
    lon1 = radians(origin.longitude)
    lat2 = radians(destination.latitude)
    lon2 = radians(destination.longitude)
    half_lat = sin((lat2 - lat1) / 2) ** 2
    half_lon = sin((lon2 - lon1) / 2) ** 2
    arc = half_lat + cos(lat1) * cos(lat2) * half_lon
    return EARTH_RADIUS_KM * 2 * asin(sqrt(arc))


def speed_kmh(moment: datetime) -> int:
    if moment.hour in PEAK_HOURS:
        return PEAK_SPEED_KMH
    return NORMAL_SPEED_KMH


def travel_minutes(origin_name: str, destination_name: str, depart_at: datetime) -> int:
    road_km = distance_km(origin_name, destination_name) * ROAD_FACTOR
    hours = road_km / speed_kmh(depart_at)
    return ceil(hours * 60)
