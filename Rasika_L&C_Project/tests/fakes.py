from copy import copy
from datetime import datetime
from decimal import Decimal

from cargomatch.errors import DuplicateError, NotFoundError
from cargomatch.models.booking import Booking
from cargomatch.models.join_request import JoinRequest
from cargomatch.models.notification import Notification
from cargomatch.models.rating import Rating
from cargomatch.models.fleet import (
    Driver,
    DriverLicence,
    PendingLicence,
    PendingVehicleDocument,
    Vehicle,
    VehicleDocument,
)
from cargomatch.models.shipment import Shipment
from cargomatch.models.tracking import TripEvent
from cargomatch.models.trip import Trip
from cargomatch.models.user import ADMIN, DRIVER, PROVIDER, SHIPPER, User


class FakeUserRepository:
    def __init__(self) -> None:
        self._users: list[User] = []
        self._business_names: dict[int, str] = {}
        self._driver_providers: dict[int, int | None] = {}
        self._next_id = 1

    def find_by_phone(self, phone: str) -> User:
        for user in self._users:
            if user.phone == phone:
                return user
        raise NotFoundError("User", phone)

    def find_by_id(self, user_id: int) -> User:
        for user in self._users:
            if user.id == user_id:
                return user
        raise NotFoundError("User", str(user_id))

    def phone_exists(self, phone: str) -> bool:
        return any(user.phone == phone for user in self._users)

    def has_admin(self) -> bool:
        return any(user.role == ADMIN for user in self._users)

    def business_name(self, user_id: int, role: str) -> str:
        if role not in {SHIPPER, PROVIDER}:
            return ""
        if user_id not in self._business_names:
            raise NotFoundError("Business", str(user_id))
        return self._business_names[user_id]

    def save_admin(self, user: User) -> User:
        return self._store(user)

    def save_shipper(self, user: User, business_name: str) -> User:
        saved = self._store(user)
        self._business_names[saved.id] = business_name
        return saved

    def save_provider(self, user: User, business_name: str) -> User:
        saved = self._store(user)
        self._business_names[saved.id] = business_name
        return saved

    def save_driver(self, user: User, provider_id: int | None = None) -> User:
        saved = self._store(user)
        self._driver_providers[saved.id] = provider_id
        return saved

    def link_driver(self, driver_id: int, provider_id: int) -> None:
        self._driver_providers[driver_id] = provider_id

    def driver_provider_id(self, driver_id: int) -> int | None:
        if driver_id not in self._driver_providers:
            raise NotFoundError("Driver", str(driver_id))
        return self._driver_providers[driver_id]

    def list_driver_users(self) -> list[User]:
        return [user for user in self._users if user.role == DRIVER]

    def _store(self, user: User) -> User:
        if self.phone_exists(user.phone):
            raise DuplicateError("Phone", user.phone)
        saved = User(
            id=self._next_id,
            name=user.name,
            phone=user.phone,
            password_hash=user.password_hash,
            password_salt=user.password_salt,
            role=user.role,
        )
        self._next_id += 1
        self._users.append(saved)
        return saved


class FakeFleetRepository:
    def __init__(self, users: FakeUserRepository) -> None:
        self._users = users
        self._vehicles: list[Vehicle] = []
        self._next_id = 1

    def save_vehicle(self, vehicle: Vehicle) -> Vehicle:
        if self.registration_exists(vehicle.registration_number):
            raise DuplicateError("Registration number", vehicle.registration_number)
        saved = copy(vehicle)
        saved.id = self._next_id
        self._next_id += 1
        self._vehicles.append(saved)
        return saved

    def find_vehicle_by_registration(self, registration_number: str) -> Vehicle:
        for vehicle in self._vehicles:
            if vehicle.registration_number == registration_number:
                return vehicle
        raise NotFoundError("Vehicle", registration_number)

    def find_vehicle_by_id(self, vehicle_id: int) -> Vehicle:
        for vehicle in self._vehicles:
            if vehicle.id == vehicle_id:
                return vehicle
        raise NotFoundError("Vehicle", str(vehicle_id))

    def list_vehicles(self, provider_id: int) -> list[Vehicle]:
        return [vehicle for vehicle in self._vehicles if vehicle.provider_id == provider_id]

    def registration_exists(self, registration_number: str) -> bool:
        return any(
            vehicle.registration_number == registration_number
            for vehicle in self._vehicles
        )

    def find_driver_by_phone(self, phone: str) -> Driver:
        user = self._users.find_by_phone(phone)
        return self.find_driver_by_id(user.id)

    def find_driver_by_id(self, driver_id: int) -> Driver:
        user = self._users.find_by_id(driver_id)
        return Driver(
            user_id=user.id,
            provider_id=self._users.driver_provider_id(driver_id),
            name=user.name,
            phone=user.phone,
        )

    def list_drivers(self, provider_id: int) -> list[Driver]:
        drivers = []
        for user in self._users.list_driver_users():
            if self._users.driver_provider_id(user.id) == provider_id:
                drivers.append(self.find_driver_by_id(user.id))
        return drivers


class FakeDocumentRepository:
    def __init__(self, fleet: FakeFleetRepository) -> None:
        self._fleet = fleet
        self._vehicle_documents: list[VehicleDocument] = []
        self._licences: list[DriverLicence] = []
        self._next_vehicle_document_id = 1
        self._next_licence_id = 1

    def find_vehicle_document(self, vehicle_id: int, document_type: str) -> VehicleDocument:
        for document in self._vehicle_documents:
            if document.vehicle_id == vehicle_id and document.document_type == document_type:
                return document
        raise NotFoundError("Vehicle document", f"{vehicle_id}:{document_type}")

    def find_vehicle_document_by_id(self, document_id: int) -> VehicleDocument:
        for document in self._vehicle_documents:
            if document.id == document_id:
                return document
        raise NotFoundError("Vehicle document", str(document_id))

    def list_vehicle_documents(self, vehicle_id: int) -> list[VehicleDocument]:
        return [
            document
            for document in self._vehicle_documents
            if document.vehicle_id == vehicle_id
        ]

    def list_pending_vehicle_documents(self) -> list[PendingVehicleDocument]:
        pending = []
        for document in self._vehicle_documents:
            if document.status != "pending":
                continue
            vehicle = self._fleet.find_vehicle_by_id(document.vehicle_id)
            pending.append(
                PendingVehicleDocument(
                    id=document.id,
                    registration_number=vehicle.registration_number,
                    document_type=document.document_type,
                    document_number=document.document_number,
                    expiry_date=document.expiry_date,
                )
            )
        return pending

    def save_vehicle_document(self, document: VehicleDocument) -> VehicleDocument:
        if document.id == 0:
            saved = copy(document)
            saved.id = self._next_vehicle_document_id
            self._next_vehicle_document_id += 1
            self._vehicle_documents.append(saved)
            return saved
        stored = self.find_vehicle_document_by_id(document.id)
        stored.document_number = document.document_number
        stored.expiry_date = document.expiry_date
        stored.status = document.status
        return stored

    def find_licence_by_driver(self, driver_id: int) -> DriverLicence:
        for licence in self._licences:
            if licence.driver_id == driver_id:
                return licence
        raise NotFoundError("Driver licence", str(driver_id))

    def find_licence_by_id(self, licence_id: int) -> DriverLicence:
        for licence in self._licences:
            if licence.id == licence_id:
                return licence
        raise NotFoundError("Driver licence", str(licence_id))

    def list_pending_licences(self) -> list[PendingLicence]:
        pending = []
        for licence in self._licences:
            if licence.status != "pending":
                continue
            driver = self._fleet.find_driver_by_id(licence.driver_id)
            pending.append(
                PendingLicence(
                    id=licence.id,
                    driver_phone=driver.phone,
                    licence_number=licence.licence_number,
                    licence_type=licence.licence_type,
                    expiry_date=licence.expiry_date,
                )
            )
        return pending

    def licence_number_exists(self, licence_number: str) -> bool:
        return any(licence.licence_number == licence_number for licence in self._licences)

    def save_licence(self, licence: DriverLicence) -> DriverLicence:
        if licence.id == 0:
            if self.licence_number_exists(licence.licence_number):
                raise DuplicateError("Licence number", licence.licence_number)
            saved = copy(licence)
            saved.id = self._next_licence_id
            self._next_licence_id += 1
            self._licences.append(saved)
            return saved
        stored = self.find_licence_by_id(licence.id)
        stored.licence_number = licence.licence_number
        stored.licence_type = licence.licence_type
        stored.expiry_date = licence.expiry_date
        stored.status = licence.status
        return stored

    def update_vehicle_document_status(self, document_id: int, status: str) -> VehicleDocument:
        document = self.find_vehicle_document_by_id(document_id)
        document.status = status
        return document

    def update_licence_status(self, licence_id: int, status: str) -> DriverLicence:
        licence = self.find_licence_by_id(licence_id)
        licence.status = status
        return licence

    def list_vehicle_documents_all(self) -> list[VehicleDocument]:
        return list(self._vehicle_documents)

    def list_licences(self) -> list[DriverLicence]:
        return list(self._licences)


class FakeShipmentRepository:
    def __init__(self) -> None:
        self._shipments: list[Shipment] = []
        self._next_id = 1

    def save(self, shipment: Shipment) -> Shipment:
        saved = copy(shipment)
        saved.id = self._next_id
        self._next_id += 1
        self._shipments.append(saved)
        return saved

    def list_for_shipper(self, shipper_id: int) -> list[Shipment]:
        return [
            shipment
            for shipment in self._shipments
            if shipment.shipper_id == shipper_id
        ]

    def find_by_id(self, shipment_id: int) -> Shipment:
        for shipment in self._shipments:
            if shipment.id == shipment_id:
                return shipment
        raise NotFoundError("Shipment", str(shipment_id))

    def list_posted(self) -> list[Shipment]:
        return [shipment for shipment in self._shipments if shipment.status == "posted"]

    def update_status(
        self,
        shipment_id: int,
        status: str,
        commit: bool = True,
    ) -> Shipment:
        shipment = self.find_by_id(shipment_id)
        shipment.status = status
        return shipment


class FakeTripRepository:
    def __init__(self) -> None:
        self._trips: list[Trip] = []
        self._next_id = 1

    def save(self, trip: Trip) -> Trip:
        saved = copy(trip)
        saved.id = self._next_id
        self._next_id += 1
        self._trips.append(saved)
        return saved

    def list_for_provider(self, provider_id: int) -> list[Trip]:
        return [trip for trip in self._trips if trip.provider_id == provider_id]

    def list_for_driver(self, driver_id: int) -> list[Trip]:
        return [trip for trip in self._trips if trip.driver_id == driver_id]

    def find_by_id(self, trip_id: int) -> Trip:
        for trip in self._trips:
            if trip.id == trip_id:
                return trip
        raise NotFoundError("Trip", str(trip_id))

    def list_open(self) -> list[Trip]:
        return [trip for trip in self._trips if trip.status in {"posted", "in_progress"}]

    def has_unfinished_vehicle(self, vehicle_id: int) -> bool:
        return any(
            trip.vehicle_id == vehicle_id and trip.status != "completed"
            for trip in self._trips
        )

    def has_unfinished_driver(self, driver_id: int) -> bool:
        return any(
            trip.driver_id == driver_id and trip.status != "completed"
            for trip in self._trips
        )

    def lock(self, trip_id: int) -> Trip:
        return self.find_by_id(trip_id)

    def update_status(self, trip_id: int, status: str) -> Trip:
        trip = self.find_by_id(trip_id)
        trip.status = status
        return trip

    def add_delay(self, trip_id: int, delay_minutes: int) -> Trip:
        trip = self.find_by_id(trip_id)
        trip.delay_minutes += delay_minutes
        return trip


class FakeBookingRepository:
    def __init__(
        self,
        shipments: FakeShipmentRepository,
        trips: FakeTripRepository | None = None,
    ) -> None:
        self._shipments = shipments
        self._trips = trips
        self._bookings: list[Booking] = []
        self._next_id = 1

    def save(self, booking: Booking, commit: bool = True) -> Booking:
        saved = copy(booking)
        saved.id = self._next_id
        self._next_id += 1
        self._bookings.append(saved)
        return saved

    def find_by_id(self, booking_id: int) -> Booking:
        for booking in self._bookings:
            if booking.id == booking_id:
                return booking
        raise NotFoundError("Booking", str(booking_id))

    def list_active_for_trip(self, trip_id: int) -> list[Booking]:
        return [
            booking
            for booking in self._bookings
            if booking.trip_id == trip_id and booking.status in {"held", "confirmed"}
        ]

    def list_for_shipper(self, shipper_id: int) -> list[Booking]:
        return [
            booking
            for booking in self._bookings
            if self._shipments.find_by_id(booking.shipment_id).shipper_id == shipper_id
        ]

    def list_for_driver(self, driver_id: int) -> list[Booking]:
        if self._trips is None:
            return list(self._bookings)
        return [
            booking
            for booking in self._bookings
            if self._trips.find_by_id(booking.trip_id).driver_id == driver_id
        ]

    def list_for_provider(self, provider_id: int) -> list[Booking]:
        if self._trips is None:
            return list(self._bookings)
        return [
            booking
            for booking in self._bookings
            if self._trips.find_by_id(booking.trip_id).provider_id == provider_id
        ]

    def list_completed_for_provider(self, provider_id: int) -> list[Booking]:
        return [
            booking
            for booking in self.list_for_provider(provider_id)
            if booking.status == "completed"
        ]

    def list_expired_holds(self, now: datetime) -> list[Booking]:
        return [
            booking
            for booking in self._bookings
            if booking.status == "held" and booking.hold_expires_at <= now
        ]

    def used_capacity_kg(self, trip_id: int) -> Decimal:
        used = Decimal("0")
        for booking in self.list_active_for_trip(trip_id):
            used += self._shipments.find_by_id(booking.shipment_id).weight_kg
        return used

    def find_active_for_shipment(self, shipment_id: int) -> Booking:
        for booking in self._bookings:
            if booking.shipment_id == shipment_id and booking.status in {
                "held",
                "confirmed",
            }:
                return booking
        raise NotFoundError("Booking", str(shipment_id))

    def update_status(
        self,
        booking_id: int,
        status: str,
        commit: bool = True,
    ) -> Booking:
        booking = self.find_by_id(booking_id)
        booking.status = status
        return booking

    def confirm(
        self,
        booking_id: int,
        pickup_otp: str,
        delivery_otp: str,
        commit: bool = True,
        response_due_at: datetime | None = None,
    ) -> Booking:
        booking = self.find_by_id(booking_id)
        booking.status = "confirmed"
        booking.pickup_otp = pickup_otp
        booking.delivery_otp = delivery_otp
        booking.driver_response = "pending"
        booking.response_due_at = response_due_at
        return booking

    def respond(self, booking_id: int, response: str, status: str, commit: bool = True) -> Booking:
        booking = self.find_by_id(booking_id)
        booking.driver_response = response
        booking.status = status
        return booking

    def list_overdue_responses(self, now: datetime) -> list[Booking]:
        return [
            booking
            for booking in self._bookings
            if booking.awaiting_driver and booking.response_due_at <= now
        ]

    def update_earliest_pickup(
        self,
        booking_id: int,
        earliest_pickup: datetime,
    ) -> Booking:
        booking = self.find_by_id(booking_id)
        booking.earliest_pickup = earliest_pickup
        return booking

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


class FakeEventRepository:
    def __init__(self) -> None:
        self._events: list[TripEvent] = []
        self._next_id = 1

    def save(self, event: TripEvent, commit: bool = True) -> TripEvent:
        saved = copy(event)
        saved.id = self._next_id
        self._next_id += 1
        self._events.append(saved)
        return saved

    def list_for_booking(self, booking_id: int) -> list[TripEvent]:
        return [event for event in self._events if event.booking_id == booking_id]


class FakeNotificationRepository:
    def __init__(self) -> None:
        self._notifications: list[Notification] = []
        self._next_id = 1

    def save(self, notification: Notification) -> Notification:
        saved = copy(notification)
        saved.id = self._next_id
        self._next_id += 1
        self._notifications.append(saved)
        return saved

    def list_for_user(self, user_id: int) -> list[Notification]:
        return [
            notification
            for notification in self._notifications
            if notification.user_id == user_id
        ]


    def mark_read(self, notification_id: int) -> Notification:
        note = next(item for item in self._notifications if item.id == notification_id)
        note.is_read = True
        return note


class FakeJoinRequestRepository:
    def __init__(self, users: FakeUserRepository) -> None:
        self._users = users
        self._requests: list[JoinRequest] = []

    def save(self, request: JoinRequest) -> JoinRequest:
        saved = copy(request)
        saved.id = len(self._requests) + 1
        self._requests.append(saved)
        return saved

    def find_by_id(self, request_id: int) -> JoinRequest:
        for request in self._requests:
            if request.id == request_id:
                return request
        raise NotFoundError("Join request", str(request_id))

    def list_pending_for_driver(self, driver_id: int) -> list[JoinRequest]:
        return [r for r in self._requests if r.driver_id == driver_id and r.status == "pending"]

    def list_pending_for_provider(self, provider_id: int) -> list[JoinRequest]:
        return [r for r in self._requests if r.provider_id == provider_id and r.status == "pending"]

    def decline(self, request_id: int) -> JoinRequest:
        request = self.find_by_id(request_id)
        request.status = "declined"
        return request

    def accept(self, request: JoinRequest) -> bool:
        if self._users.driver_provider_id(request.driver_id) is not None:
            return False
        self._users.link_driver(request.driver_id, request.provider_id)
        for other in self.list_pending_for_driver(request.driver_id):
            other.status = "accepted" if other.id == request.id else "declined"
        return True


class FakeRatingRepository:
    def __init__(self) -> None:
        self._ratings: list[Rating] = []
        self._next_id = 1

    def save(self, rating: Rating) -> Rating:
        try:
            self.find_by_booking_and_rater(rating.booking_id, rating.rater_id)
        except NotFoundError:
            saved = copy(rating)
            saved.id = self._next_id
            self._next_id += 1
            self._ratings.append(saved)
            return saved
        raise DuplicateError("Rating", str(rating.booking_id))

    def find_by_booking_and_rater(self, booking_id: int, rater_id: int) -> Rating:
        for rating in self._ratings:
            if rating.booking_id == booking_id and rating.rater_id == rater_id:
                return rating
        raise NotFoundError("Rating", f"{booking_id}:{rater_id}")

    def list_for_ratee(self, ratee_id: int) -> list[Rating]:
        return [rating for rating in self._ratings if rating.ratee_id == ratee_id]



