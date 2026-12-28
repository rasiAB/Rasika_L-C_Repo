import logging
from datetime import date, datetime, timedelta

from cargomatch.errors import CargoMatchError
from cargomatch.logging_setup import configure_logging
from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.shipment import NewShipment
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import NewProvider, NewShipper
from cargomatch.repositories.connection import apply_schema, connect
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.join_request_repository import JoinRequestRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.join_service import JoinService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.trip_service import TripService
from cargomatch.services.verification_service import VerificationService
from config import load_admin_account, load_database_settings

logger = logging.getLogger(__name__)

SHIPPER_PHONE = "9111111111"
SHIPPER_PASSWORD = "shipper123"
PROVIDER_PHONE = "9222222222"
PROVIDER_PASSWORD = "provider123"
DRIVER_PHONE = "9444444444"
DRIVER_PASSWORD = "driver123"
VEHICLE_REGISTRATION = "MH12AB1234"


def main() -> None:
    configure_logging()
    try:
        _seed()
    except CargoMatchError as error:
        logger.error("%s", error)
        print(error)


def _seed() -> None:
    settings = load_database_settings()
    connection = connect(settings)
    try:
        apply_schema(connection)
        users = UserRepository(connection)
        fleet_repo = FleetRepository(connection)
        documents = DocumentRepository(connection)
        auth = AuthService(users)
        fleet = FleetService(users, fleet_repo, documents)
        shipments = ShipmentService(ShipmentRepository(connection))
        trips = TripService(fleet_repo, documents, TripRepository(connection))
        verification = VerificationService(documents)
        auth.seed_admin(load_admin_account())
        shipper = _ensure_shipper(auth, users)
        provider = _ensure_provider(auth, users)
        joins = JoinService(
            users,
            fleet_repo,
            JoinRequestRepository(connection),
            NotificationRepository(connection),
        )
        _ensure_driver(auth, joins, users, provider.user_id)
        _ensure_vehicle(fleet, fleet_repo, provider.user_id)
        _ensure_papers(fleet, documents, verification, fleet_repo, provider.user_id)
        _ensure_trip(trips, provider.user_id)
        _ensure_shipments(shipments, shipper.user_id)
        print("Sample data is ready")
    finally:
        connection.close()


def _ensure_shipper(auth: AuthService, users: UserRepository):
    if users.phone_exists(SHIPPER_PHONE):
        return auth.login(SHIPPER_PHONE, SHIPPER_PASSWORD)
    return auth.register_shipper(
        NewShipper("Asha Patil", "Patil Traders", SHIPPER_PHONE, SHIPPER_PASSWORD)
    )


def _ensure_provider(auth: AuthService, users: UserRepository):
    if users.phone_exists(PROVIDER_PHONE):
        return auth.login(PROVIDER_PHONE, PROVIDER_PASSWORD)
    return auth.register_provider(
        NewProvider("Ravi Shah", "Shah Fleet", PROVIDER_PHONE, PROVIDER_PASSWORD)
    )


def _ensure_driver(
    auth: AuthService,
    joins: JoinService,
    users: UserRepository,
    provider_id: int,
) -> None:
    if users.phone_exists(DRIVER_PHONE):
        return
    driver = auth.register_driver(NewDriver("Suresh More", DRIVER_PHONE, DRIVER_PASSWORD))
    invite = joins.invite(provider_id, DRIVER_PHONE)
    joins.accept(driver.user_id, invite.id)


def _ensure_vehicle(fleet: FleetService, fleet_repo: FleetRepository, provider_id: int) -> None:
    if fleet_repo.registration_exists(VEHICLE_REGISTRATION):
        return
    fleet.add_vehicle(
        provider_id,
        NewVehicle(VEHICLE_REGISTRATION, "closed", "10000"),
    )


def _ensure_papers(
    fleet: FleetService,
    documents: DocumentRepository,
    verification: VerificationService,
    fleet_repo: FleetRepository,
    provider_id: int,
) -> None:
    expiry = (date.today() + timedelta(days=365)).isoformat()
    vehicle = fleet_repo.find_vehicle_by_registration(VEHICLE_REGISTRATION)
    for document_type in VEHICLE_DOCUMENT_TYPES:
        fleet.save_vehicle_document(
            provider_id,
            VehicleDocumentDetails(
                VEHICLE_REGISTRATION,
                document_type,
                f"{document_type.upper()}-1001",
                expiry,
            ),
        )
    driver = fleet_repo.find_driver_by_phone(DRIVER_PHONE)
    fleet.save_licence(driver.user_id, LicenceDetails("MH1420110012345", "HMV", expiry))
    for document in documents.list_vehicle_documents(vehicle.id):
        verification.verify_vehicle_document(document.id)
    licence = documents.find_licence_by_driver(driver.user_id)
    verification.verify_licence(licence.id)


def _ensure_shipments(shipments: ShipmentService, shipper_id: int) -> None:
    existing = shipments.list_shipments(shipper_id)
    pickups = {shipment.pickup_location for shipment in existing}
    day = datetime.now().replace(hour=19, minute=30, second=0, microsecond=0) + timedelta(days=1)
    end = day.replace(hour=22, minute=0)
    if "Mumbai" not in pickups:
        shipments.post_shipment(
            shipper_id,
            NewShipment(
                "Cotton bales",
                "2000",
                "general",
                "Mumbai",
                "Pune",
                day.strftime("%Y-%m-%d %H:%M"),
                end.strftime("%Y-%m-%d %H:%M"),
            ),
        )
    if "Mumbai Outskirts" not in pickups:
        shipments.post_shipment(
            shipper_id,
            NewShipment(
                "Machine parts",
                "1500",
                "general",
                "Mumbai Outskirts",
                "Pune",
                day.strftime("%Y-%m-%d %H:%M"),
                end.strftime("%Y-%m-%d %H:%M"),
            ),
        )
    if "Mumbai Far" not in pickups:
        shipments.post_shipment(
            shipper_id,
            NewShipment(
                "Tiles",
                "1000",
                "general",
                "Mumbai Far",
                "Pune",
                day.strftime("%Y-%m-%d %H:%M"),
                end.strftime("%Y-%m-%d %H:%M"),
            ),
        )


def _ensure_trip(trips: TripService, provider_id: int) -> None:
    open_trips = [
        trip
        for trip in trips.list_trips(provider_id)
        if trip.status != "completed"
    ]
    if open_trips:
        return
    arrival = datetime.now().replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=1)
    trips.post_trip(
        provider_id,
        NewTrip(
            VEHICLE_REGISTRATION,
            DRIVER_PHONE,
            "Pune",
            "Mumbai",
            arrival.strftime("%Y-%m-%d %H:%M"),
            "60",
        ),
    )


if __name__ == "__main__":
    main()
