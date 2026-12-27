from copy import copy

from cargomatch.errors import DuplicateError, NotFoundError
from cargomatch.models.fleet import (
    Driver,
    DriverLicence,
    PendingLicence,
    PendingVehicleDocument,
    Vehicle,
    VehicleDocument,
)
from cargomatch.models.shipment import Shipment
from cargomatch.models.trip import Trip
from cargomatch.models.user import ADMIN, DRIVER, PROVIDER, SHIPPER, User


class FakeUserRepository:
    def __init__(self) -> None:
        self._users: list[User] = []
        self._business_names: dict[int, str] = {}
        self._driver_providers: dict[int, int] = {}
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

    def save_driver(self, user: User, provider_id: int) -> User:
        saved = self._store(user)
        self._driver_providers[saved.id] = provider_id
        return saved

    def driver_provider_id(self, driver_id: int) -> int:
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



