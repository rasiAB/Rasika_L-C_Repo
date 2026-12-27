import logging
from datetime import date

from cargomatch.errors import DuplicateError, ForbiddenError, NotFoundError
from cargomatch.models.fleet import (
    LICENCE_TYPES,
    PENDING,
    VEHICLE_DOCUMENT_TYPES,
    VEHICLE_TYPES,
    Driver,
    DriverLicence,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    Vehicle,
    VehicleDocument,
    VehicleDocumentDetails,
)
from cargomatch.models.user import DRIVER, User
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.passwords import hash_password
from cargomatch.services.validation import (
    require_choice,
    require_date,
    require_password,
    require_phone,
    require_positive_number,
    require_text,
)

logger = logging.getLogger(__name__)


class FleetService:
    def __init__(
        self,
        users: UserRepository,
        fleet: FleetRepository,
        documents: DocumentRepository,
    ) -> None:
        self._users = users
        self._fleet = fleet
        self._documents = documents

    def add_vehicle(self, provider_id: int, details: NewVehicle) -> Vehicle:
        registration = require_text(details.registration_number, "Registration number").upper()
        if self._fleet.registration_exists(registration):
            raise DuplicateError("Registration number", registration)
        vehicle = Vehicle(
            id=0,
            provider_id=provider_id,
            registration_number=registration,
            vehicle_type=require_choice(details.vehicle_type, "Vehicle type", VEHICLE_TYPES),
            capacity_kg=require_positive_number(details.capacity_kg, "Capacity"),
        )
        saved = self._fleet.save_vehicle(vehicle)
        logger.info("Provider %s added vehicle %s", provider_id, saved.registration_number)
        return saved

    def list_vehicles(self, provider_id: int) -> list[Vehicle]:
        return self._fleet.list_vehicles(provider_id)

    def add_driver(self, provider_id: int, details: NewDriver) -> Driver:
        phone = require_phone(details.phone)
        if self._users.phone_exists(phone):
            raise DuplicateError("Phone", phone)
        password_hash, salt = hash_password(require_password(details.password))
        user = User(
            id=0,
            name=require_text(details.name, "Name"),
            phone=phone,
            password_hash=password_hash,
            password_salt=salt,
            role=DRIVER,
        )
        saved = self._users.save_driver(user, provider_id)
        logger.info("Provider %s added driver %s", provider_id, saved.phone)
        return Driver(
            user_id=saved.id,
            provider_id=provider_id,
            name=saved.name,
            phone=saved.phone,
        )

    def list_drivers(self, provider_id: int) -> list[Driver]:
        return self._fleet.list_drivers(provider_id)

    def save_vehicle_document(
        self,
        provider_id: int,
        details: VehicleDocumentDetails,
    ) -> VehicleDocument:
        vehicle = self._owned_vehicle(provider_id, details.registration_number)
        document_type = require_choice(
            details.document_type,
            "Document type",
            VEHICLE_DOCUMENT_TYPES,
        )
        expiry = require_date(details.expiry_date, "Expiry date")
        document_id = self._existing_vehicle_document_id(vehicle.id, document_type)
        document = VehicleDocument(
            id=document_id,
            vehicle_id=vehicle.id,
            document_type=document_type,
            document_number=require_text(details.document_number, "Document number"),
            expiry_date=expiry,
            status=PENDING,
        )
        saved = self._documents.save_vehicle_document(document)
        logger.info(
            "Stored %s document for vehicle %s as pending",
            saved.document_type,
            vehicle.registration_number,
        )
        return saved

    def save_licence(self, provider_id: int, details: LicenceDetails) -> DriverLicence:
        driver = self._owned_driver(provider_id, details.driver_phone)
        licence_number = require_text(details.licence_number, "Licence number").upper()
        self._ensure_licence_number_available(driver.user_id, licence_number)
        licence_id = self._existing_licence_id(driver.user_id)
        licence = DriverLicence(
            id=licence_id,
            driver_id=driver.user_id,
            licence_number=licence_number,
            licence_type=require_choice(details.licence_type, "Licence type", LICENCE_TYPES),
            expiry_date=require_date(details.expiry_date, "Expiry date"),
            status=PENDING,
        )
        saved = self._documents.save_licence(licence)
        logger.info("Stored licence for driver %s as pending", driver.phone)
        return saved

    def vehicle_documents(self, provider_id: int, registration_number: str) -> list[VehicleDocument]:
        vehicle = self._owned_vehicle(provider_id, registration_number)
        return self._documents.list_vehicle_documents(vehicle.id)

    def driver_licence(self, provider_id: int, driver_phone: str) -> DriverLicence:
        driver = self._owned_driver(provider_id, driver_phone)
        return self._documents.find_licence_by_driver(driver.user_id)

    def driver_licence_for_self(self, driver_id: int) -> DriverLicence:
        self._fleet.find_driver_by_id(driver_id)
        return self._documents.find_licence_by_driver(driver_id)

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

    def _existing_vehicle_document_id(self, vehicle_id: int, document_type: str) -> int:
        try:
            return self._documents.find_vehicle_document(vehicle_id, document_type).id
        except NotFoundError:
            return 0

    def _existing_licence_id(self, driver_id: int) -> int:
        try:
            return self._documents.find_licence_by_driver(driver_id).id
        except NotFoundError:
            return 0

    def _ensure_licence_number_available(self, driver_id: int, licence_number: str) -> None:
        if not self._documents.licence_number_exists(licence_number):
            return
        try:
            current = self._documents.find_licence_by_driver(driver_id)
        except NotFoundError as error:
            raise DuplicateError("Licence number", licence_number) from error
        if current.licence_number != licence_number:
            raise DuplicateError("Licence number", licence_number)


def is_expired(expiry_date: date, today: date) -> bool:
    return expiry_date < today
