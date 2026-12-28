import logging

from cargomatch.errors import EligibilityError, ForbiddenError, NotFoundError, ValidationError
from cargomatch.models.fleet import Driver, Vehicle
from cargomatch.models.trip import NewTrip, Trip
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.services.papers import ensure_driver_ready, ensure_vehicle_ready
from cargomatch.services.validation import (
    require_datetime,
    require_location,
    require_phone,
    require_text,
    require_whole_number,
)

logger = logging.getLogger(__name__)


class TripService:
    def __init__(
        self,
        fleet: FleetRepository,
        documents: DocumentRepository,
        trips: TripRepository,
    ) -> None:
        self._fleet = fleet
        self._documents = documents
        self._trips = trips

    def post_trip(self, provider_id: int, details: NewTrip) -> Trip:
        vehicle = self._owned_vehicle(provider_id, details.registration_number)
        driver = self._owned_driver(provider_id, details.driver_phone)
        ensure_vehicle_ready(self._documents, vehicle)
        ensure_driver_ready(self._documents, driver)
        self._ensure_free(vehicle, driver)
        trip = Trip(
            id=0,
            provider_id=provider_id,
            vehicle_id=vehicle.id,
            driver_id=driver.user_id,
            origin=_known_location(details.origin, "Origin"),
            drop_point=_known_location(details.drop_point, "Drop point"),
            arrival_time=require_datetime(details.arrival_time, "Arrival time"),
            unload_minutes=require_whole_number(details.unload_minutes, "Unload minutes"),
        )
        saved = self._trips.save(trip)
        logger.info("Provider %s posted trip %s", provider_id, saved.id)
        return saved

    def list_trips(self, provider_id: int) -> list[Trip]:
        return self._trips.list_for_provider(provider_id)

    def driver_trips(self, driver_id: int) -> list[Trip]:
        return self._trips.list_for_driver(driver_id)

    def owned_trip(self, provider_id: int, trip_id: int) -> Trip:
        trip = self._trips.find_by_id(trip_id)
        if trip.provider_id != provider_id:
            raise ForbiddenError("You can use only your own trips")
        return trip

    def assigned_trip(self, driver_id: int, trip_id: int) -> Trip:
        trip = self._trips.find_by_id(trip_id)
        if trip.driver_id != driver_id:
            raise ForbiddenError("You can use only trips assigned to you")
        return trip

    def _owned_vehicle(self, provider_id: int, registration_number: str) -> Vehicle:
        vehicle = self._fleet.find_vehicle_by_registration(
            require_text(registration_number, "Registration number").upper()
        )
        if vehicle.provider_id != provider_id:
            raise ForbiddenError("You can use only your own vehicles")
        return vehicle

    def _owned_driver(self, provider_id: int, driver_phone: str) -> Driver:
        driver = self._fleet.find_driver_by_phone(require_phone(driver_phone))
        if driver.provider_id != provider_id:
            raise ForbiddenError("You can use only your own drivers")
        return driver

    def _ensure_free(self, vehicle: Vehicle, driver: Driver) -> None:
        if self._trips.has_unfinished_vehicle(vehicle.id):
            raise EligibilityError(
                f"Vehicle {vehicle.registration_number} already has an unfinished trip"
            )
        if self._trips.has_unfinished_driver(driver.user_id):
            raise EligibilityError(
                f"Driver {driver.phone} already has an unfinished trip"
            )


def _known_location(name: str, field: str) -> str:
    try:
        return require_location(name, field)
    except NotFoundError as error:
        raise ValidationError(f"{field} is not in the configured location list") from error
