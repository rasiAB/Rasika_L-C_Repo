from datetime import datetime, timedelta
from decimal import Decimal

from cargomatch.errors import NotFoundError
from cargomatch.models.booking import Match
from cargomatch.models.fleet import Vehicle
from cargomatch.models.pricing import PickupChoices
from cargomatch.models.shipment import Shipment
from cargomatch.models.trip import Trip
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.services.hold_service import HoldService
from cargomatch.services.papers import papers_are_ready
from cargomatch.services.pickup import pickup_choices, preferred_time
from cargomatch.services.pricing import price_for
from cargomatch.services.ranking import rank_matches
from cargomatch.services.travel import distance_km, travel_minutes
from config import ALLOWED_VEHICLE_TYPES, BUFFER_MINUTES, DETOUR_LIMIT_KM


class MatchingService:
    def __init__(
        self,
        trips: TripRepository,
        shipments: ShipmentRepository,
        fleet: FleetRepository,
        documents: DocumentRepository,
        bookings: BookingRepository,
        holds: HoldService,
    ) -> None:
        self._trips = trips
        self._shipments = shipments
        self._fleet = fleet
        self._documents = documents
        self._bookings = bookings
        self._holds = holds

    def matches_for_shipment(self, shipment_id: int) -> list[Match]:
        self._holds.release_expired()
        shipment = self._shipments.find_by_id(shipment_id)
        if shipment.status != "posted":
            return []
        matches = []
        for trip in self._trips.list_open():
            match = self._match(trip, shipment)
            if match is not None:
                matches.append(match)
        return rank_matches(matches, self._shipments)

    def offers_for_shipment(
        self,
        shipment_id: int,
        preferred: str = "",
    ) -> list[tuple[Match, PickupChoices]]:
        shipment = self._shipments.find_by_id(shipment_id)
        chosen = preferred_time(
            preferred,
            shipment.pickup_window_start,
            shipment.pickup_window_end,
        )
        return [
            (match, pickup_choices(match, chosen))
            for match in self.matches_for_shipment(shipment_id)
        ]

    def trip_matches_shipment(
        self,
        trip_id: int,
        shipment_id: int,
        release_holds: bool = True,
        buffered: bool = True,
    ) -> Match | None:
        if release_holds:
            self._holds.release_expired()
        trip = self._trips.find_by_id(trip_id)
        shipment = self._shipments.find_by_id(shipment_id)
        return self._match(trip, shipment, buffered)

    def return_loads_for_trip(self, trip_id: int) -> list[Match]:
        self._holds.release_expired()
        trip = self._trips.find_by_id(trip_id)
        matches = []
        for shipment in self._shipments.list_posted():
            match = self._match(trip, shipment)
            if match is not None:
                matches.append(match)
        return rank_matches(matches, self._shipments)

    def shipment_for(self, shipment_id: int) -> Shipment:
        return self._shipments.find_by_id(shipment_id)

    def _match(
        self,
        trip: Trip,
        shipment: Shipment,
        buffered: bool = True,
    ) -> Match | None:
        vehicle = self._fleet.find_vehicle_by_id(trip.vehicle_id)
        driver = self._fleet.find_driver_by_id(trip.driver_id)
        if not papers_are_ready(self._documents, vehicle, driver):
            return None
        if not _type_suits(vehicle, shipment):
            return None
        detour = Decimal(str(round(distance_km(trip.drop_point, shipment.pickup_location), 2)))
        if detour > DETOUR_LIMIT_KM:
            return None
        free = vehicle.capacity_kg - self._used_capacity(trip.id, shipment)
        if shipment.weight_kg > free:
            return None
        reach = _reach_time(trip, shipment, BUFFER_MINUTES)
        unbuffered = _reach_time(trip, shipment, 0)
        deadline_reach = reach if buffered else unbuffered
        if deadline_reach > shipment.pickup_window_end:
            return None
        earliest = max(reach, shipment.pickup_window_start)
        extra = detour if detour > 0 else Decimal("0")
        price = price_for(shipment, vehicle.vehicle_type, extra)
        return Match(
            trip_id=trip.id,
            shipment_id=shipment.id,
            vehicle_id=vehicle.id,
            driver_id=driver.user_id,
            registration_number=vehicle.registration_number,
            earliest_pickup=earliest,
            reach_time=reach,
            detour_km=detour,
            extra_distance_km=extra,
            estimated_cost=price.total,
            free_capacity_kg=free,
            utilisation=_utilisation(vehicle, free, shipment),
            reasons=_reasons(vehicle, shipment, detour, earliest),
            vehicle_type=vehicle.vehicle_type,
            driver_name=driver.name,
            unbuffered_reach_time=unbuffered,
            price=price,
        )

    def _used_capacity(self, trip_id: int, shipment: Shipment) -> Decimal:
        used = self._bookings.used_capacity_kg(trip_id)
        try:
            active = self._bookings.find_active_for_shipment(shipment.id)
        except NotFoundError:
            return used
        if active.trip_id == trip_id:
            return used - shipment.weight_kg
        return used


def _type_suits(vehicle: Vehicle, shipment: Shipment) -> bool:
    allowed = ALLOWED_VEHICLE_TYPES[shipment.handling_type]
    return vehicle.vehicle_type in allowed


def _reach_time(trip: Trip, shipment: Shipment, buffer_minutes: int) -> datetime:
    ready = trip.arrival_time + timedelta(
        minutes=trip.unload_minutes + trip.delay_minutes + buffer_minutes
    )
    travel = travel_minutes(trip.drop_point, shipment.pickup_location, ready)
    return ready + timedelta(minutes=travel)


def _utilisation(vehicle: Vehicle, free: Decimal, shipment: Shipment) -> Decimal:
    used = vehicle.capacity_kg - free + shipment.weight_kg
    return (used / vehicle.capacity_kg).quantize(Decimal("0.01"))


def _reasons(
    vehicle: Vehicle,
    shipment: Shipment,
    detour: Decimal,
    earliest: datetime,
) -> tuple[str, ...]:
    reasons = [
        "documents verified and unexpired",
        f"{vehicle.vehicle_type} suits {shipment.handling_type}",
        "capacity available",
        f"earliest pickup {earliest.strftime('%Y-%m-%d %H:%M')}",
    ]
    if detour > 0:
        reasons.append(f"outskirts detour {detour} km")
    return tuple(reasons)
