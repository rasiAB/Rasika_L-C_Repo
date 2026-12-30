from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from cargomatch.models.booking import Match
from cargomatch.models.shipment import Shipment
from cargomatch.models.trip import Trip
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.services.hold_service import HoldService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.travel import distance_km, travel_minutes
from config import BUFFER_MINUTES, DETOUR_LIMIT_KM


@dataclass(frozen=True)
class Consolidation:
    trip_id: int
    shipment_ids: tuple[int, ...]
    total_weight_kg: Decimal
    reasons: tuple[str, ...]


class ConsolidationService:
    def __init__(
        self,
        trips: TripRepository,
        shipments: ShipmentRepository,
        fleet: FleetRepository,
        bookings: BookingRepository,
        holds: HoldService,
        matching: MatchingService,
    ) -> None:
        self._trips = trips
        self._shipments = shipments
        self._fleet = fleet
        self._bookings = bookings
        self._holds = holds
        self._matching = matching

    def consolidate(self, trip_id: int) -> Consolidation:
        self._holds.release_expired()
        trip = self._trips.find_by_id(trip_id)
        vehicle = self._fleet.find_vehicle_by_id(trip.vehicle_id)
        free = vehicle.capacity_kg - self._bookings.used_capacity_kg(trip.id)
        matches = self._matching.return_loads_for_trip(trip.id)
        chosen, current_place, current_time, remaining = self._seed(
            trip,
            free,
            matches,
        )
        for match in matches:
            shipment = self._shipments.find_by_id(match.shipment_id)
            if shipment.id in {item.id for item in chosen}:
                continue
            if not chosen or shipment.drop_location != chosen[0].drop_location:
                continue
            if shipment.weight_kg > remaining:
                continue
            if distance_km(trip.drop_point, shipment.pickup_location) > DETOUR_LIMIT_KM:
                continue
            reach = _reach_from(current_place, current_time, shipment)
            if reach > shipment.pickup_window_end:
                continue
            chosen.append(shipment)
            remaining -= shipment.weight_kg
            current_place = shipment.pickup_location
            current_time = max(reach, shipment.pickup_window_start)
        total = sum((item.weight_kg for item in chosen), Decimal("0"))
        reasons = (
            "same drop location",
            "combined weight within free capacity",
            "each pickup within the detour limit",
            "pickup windows remain reachable in collection order",
        )
        return Consolidation(
            trip_id=trip.id,
            shipment_ids=tuple(item.id for item in chosen),
            total_weight_kg=total,
            reasons=reasons,
        )

    def _seed(
        self,
        trip: Trip,
        free: Decimal,
        matches: list[Match],
    ) -> tuple[list[Shipment], str, datetime, Decimal]:
        ready = trip.arrival_time + timedelta(
            minutes=trip.unload_minutes + trip.delay_minutes + BUFFER_MINUTES
        )
        if not matches:
            return [], trip.drop_point, ready, free
        first = self._shipments.find_by_id(matches[0].shipment_id)
        earliest = matches[0].earliest_pickup
        return [first], first.pickup_location, earliest, free - first.weight_kg


def _reach_from(place: str, current_time: datetime, shipment: Shipment) -> datetime:
    travel = travel_minutes(place, shipment.pickup_location, current_time)
    return current_time + timedelta(minutes=travel)
