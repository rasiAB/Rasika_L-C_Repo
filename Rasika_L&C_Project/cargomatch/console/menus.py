from collections.abc import Callable

from cargomatch.console.prompts import ask_parsed, ask_password, choose, choose_form
from cargomatch.errors import CargoMatchError, FormCancelled, ValidationError
from cargomatch.models.fleet import (
    LICENCE_TYPES,
    VEHICLE_DOCUMENT_TYPES,
    VEHICLE_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.shipment import HANDLING_TYPES, NewShipment
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import Session
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.trip_service import TripService
from cargomatch.services.validation import (
    require_date,
    require_datetime,
    require_phone,
    require_positive_number,
    require_text,
    require_whole_number,
)
from cargomatch.services.verification_service import VerificationService
from config import LOCATIONS


def run_shipper_menu(session: Session, shipments: ShipmentService) -> None:
    options = ("Post shipment", "List my shipments", "Log out")
    while True:
        choice = choose("Shipper menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _shipper_action(session, shipments, choice))


def run_provider_menu(
    session: Session,
    fleet: FleetService,
    trips: TripService,
) -> None:
    options = (
        "Add vehicle",
        "Add driver",
        "Store vehicle document",
        "Store driver licence",
        "List vehicles",
        "List drivers",
        "Post trip",
        "List trips",
        "Log out",
    )
    while True:
        choice = choose("Provider menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _provider_action(session, fleet, trips, choice))


def run_driver_menu(session: Session, fleet: FleetService) -> None:
    options = ("Show my licence", "Log out")
    while True:
        choice = choose("Driver menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _show_driver_licence(session, fleet))


def run_admin_menu(verification: VerificationService) -> None:
    options = (
        "List pending documents",
        "Verify vehicle document",
        "Reject vehicle document",
        "Verify driver licence",
        "Reject driver licence",
        "Log out",
    )
    while True:
        choice = choose("Admin menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _admin_action(verification, choice))


def _run_action(action: Callable[[], None]) -> None:
    while True:
        try:
            action()
            return
        except FormCancelled:
            return
        except ValidationError as error:
            print(error)
        except CargoMatchError as error:
            print(error)
            return


def _shipper_action(session: Session, shipments: ShipmentService, choice: str) -> None:
    if choice == "Post shipment":
        saved = shipments.post_shipment(
            session.user_id,
            NewShipment(
                str(ask_parsed("Goods", lambda value: require_text(value, "Goods"))),
                str(ask_parsed("Weight in kg", lambda value: require_positive_number(value, "Weight"))),
                choose_form("Handling type", HANDLING_TYPES),
                choose_form("Pickup location", _location_names()),
                choose_form("Drop location", _location_names()),
                str(ask_parsed("Pickup window start (YYYY-MM-DD HH:MM)", _parse_datetime("Pickup window start"))),
                str(ask_parsed("Pickup window end (YYYY-MM-DD HH:MM)", _parse_datetime("Pickup window end"))),
            ),
        )
        print(f"Shipment {saved.id} posted")
        return
    _print_shipments(shipments.list_shipments(session.user_id))


def _provider_action(
    session: Session,
    fleet: FleetService,
    trips: TripService,
    choice: str,
) -> None:
    provider_id = session.user_id
    if choice == "Add vehicle":
        vehicle = fleet.add_vehicle(
            provider_id,
            NewVehicle(
                str(ask_parsed("Registration number", lambda value: require_text(value, "Registration number"))),
                choose_form("Vehicle type", VEHICLE_TYPES),
                str(ask_parsed("Capacity in kg", lambda value: require_positive_number(value, "Capacity"))),
            ),
        )
        print(f"Vehicle {vehicle.registration_number} added")
        return
    if choice == "Add driver":
        driver = fleet.add_driver(
            provider_id,
            NewDriver(
                str(ask_parsed("Driver name", lambda value: require_text(value, "Name"))),
                str(ask_parsed("Driver phone", require_phone)),
                ask_password("Driver password"),
            ),
        )
        print(f"Driver {driver.phone} added")
        return
    if choice == "Store vehicle document":
        document = fleet.save_vehicle_document(
            provider_id,
            VehicleDocumentDetails(
                str(ask_parsed("Registration number", lambda value: require_text(value, "Registration number"))),
                choose_form("Document type", VEHICLE_DOCUMENT_TYPES),
                str(ask_parsed("Document number", lambda value: require_text(value, "Document number"))),
                str(ask_parsed("Expiry date (YYYY-MM-DD)", _parse_date("Expiry date"))),
            ),
        )
        print(f"{document.document_type} document saved as {document.status}")
        return
    if choice == "Store driver licence":
        licence = fleet.save_licence(
            provider_id,
            LicenceDetails(
                str(ask_parsed("Driver phone", require_phone)),
                str(ask_parsed("Licence number", lambda value: require_text(value, "Licence number"))),
                choose_form("Licence type", LICENCE_TYPES),
                str(ask_parsed("Expiry date (YYYY-MM-DD)", _parse_date("Expiry date"))),
            ),
        )
        print(f"Licence saved as {licence.status}")
        return
    if choice == "List vehicles":
        _print_vehicles(fleet.list_vehicles(provider_id))
        return
    if choice == "List drivers":
        _print_drivers(fleet.list_drivers(provider_id))
        return
    if choice == "Post trip":
        trip = trips.post_trip(
            provider_id,
            NewTrip(
                str(ask_parsed("Registration number", lambda value: require_text(value, "Registration number"))),
                str(ask_parsed("Driver phone", require_phone)),
                choose_form("Origin", _location_names()),
                choose_form("Drop point", _location_names()),
                str(ask_parsed("Arrival time (YYYY-MM-DD HH:MM)", _parse_datetime("Arrival time"))),
                str(ask_parsed("Unload minutes", lambda value: require_whole_number(value, "Unload minutes"))),
            ),
        )
        print(f"Trip {trip.id} posted")
        return
    _print_trips(trips.list_trips(provider_id))


def _show_driver_licence(session: Session, fleet: FleetService) -> None:
    licence = fleet.driver_licence_for_self(session.user_id)
    print(
        f"Licence {licence.licence_number} ({licence.licence_type}) "
        f"expires {licence.expiry_date} and is {licence.status}"
    )


def _admin_action(verification: VerificationService, choice: str) -> None:
    if choice == "List pending documents":
        _print_pending(verification)
        return
    item_id = int(ask_parsed("Document id", _parse_id))
    if choice == "Verify vehicle document":
        document = verification.verify_vehicle_document(item_id)
        print(f"Vehicle document {document.id} is {document.status}")
        return
    if choice == "Reject vehicle document":
        document = verification.reject_vehicle_document(item_id)
        print(f"Vehicle document {document.id} is {document.status}")
        return
    if choice == "Verify driver licence":
        licence = verification.verify_licence(item_id)
        print(f"Driver licence {licence.id} is {licence.status}")
        return
    licence = verification.reject_licence(item_id)
    print(f"Driver licence {licence.id} is {licence.status}")


def _print_pending(verification: VerificationService) -> None:
    documents = verification.pending_vehicle_documents()
    licences = verification.pending_licences()
    if not documents and not licences:
        print("No pending documents")
        return
    for document in documents:
        print(
            f"Vehicle document {document.id}: {document.registration_number} "
            f"{document.document_type} {document.document_number} "
            f"expires {document.expiry_date}"
        )
    for licence in licences:
        print(
            f"Driver licence {licence.id}: {licence.driver_phone} "
            f"{licence.licence_number} expires {licence.expiry_date}"
        )


def _print_shipments(shipments) -> None:
    if not shipments:
        print("No shipments")
        return
    for shipment in shipments:
        print(
            f"{shipment.id}: {shipment.goods}, {shipment.weight_kg} kg, "
            f"{shipment.pickup_location} to {shipment.drop_location}"
        )


def _print_vehicles(vehicles) -> None:
    if not vehicles:
        print("No vehicles")
        return
    for vehicle in vehicles:
        print(
            f"{vehicle.registration_number}: {vehicle.vehicle_type}, "
            f"{vehicle.capacity_kg} kg"
        )


def _print_drivers(drivers) -> None:
    if not drivers:
        print("No drivers")
        return
    for driver in drivers:
        print(f"{driver.name} ({driver.phone})")


def _print_trips(trips) -> None:
    if not trips:
        print("No trips")
        return
    for trip in trips:
        print(
            f"{trip.id}: vehicle {trip.vehicle_id}, driver {trip.driver_id}, "
            f"{trip.origin} to {trip.drop_point}"
        )


def _location_names() -> tuple[str, ...]:
    return tuple(location.name for location in LOCATIONS)


def _parse_id(value: str) -> int:
    if not value.isdigit():
        raise ValidationError("Document id must be a number")
    return int(value)


def _parse_date(field: str) -> Callable[[str], str]:
    def parse(value: str) -> str:
        require_date(value, field)
        return value

    return parse


def _parse_datetime(field: str) -> Callable[[str], str]:
    def parse(value: str) -> str:
        require_datetime(value, field)
        return value

    return parse
