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
from cargomatch.services.validation import (
    require_date,
    require_datetime,
    require_phone,
    require_positive_number,
    require_text,
    require_whole_number,
)
from config import LOCATIONS


def run_shipper_menu(session: Session, app) -> None:
    options = (
        "Post shipment",
        "List my shipments",
        "Find matches",
        "Hold a match",
        "Confirm booking",
        "Show contacts",
        "Show OTPs",
        "Show tracking",
        "Rate provider",
        "Notifications",
        "Log out",
    )
    while True:
        choice = choose("Shipper menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _shipper_action(session, app, choice))


def run_provider_menu(session: Session, app) -> None:
    options = (
        "Add vehicle",
        "Add driver",
        "Store vehicle document",
        "Store driver licence",
        "List vehicles",
        "List drivers",
        "Post trip",
        "List trips",
        "Return loads",
        "Consolidate trip",
        "Show contacts",
        "Rate shipper",
        "Performance",
        "Notifications",
        "Log out",
    )
    while True:
        choice = choose("Provider menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _provider_action(session, app, choice))


def run_driver_menu(session: Session, app) -> None:
    options = (
        "Show my licence",
        "List my bookings",
        "Enter pickup OTP",
        "Enter delivery OTP",
        "Report delay",
        "Show contacts",
        "Show tracking",
        "Notifications",
        "Log out",
    )
    while True:
        choice = choose("Driver menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _driver_action(session, app, choice))


def run_admin_menu(app) -> None:
    options = (
        "List pending documents",
        "Verify vehicle document",
        "Reject vehicle document",
        "Verify driver licence",
        "Reject driver licence",
        "Send expiry alerts",
        "Log out",
    )
    while True:
        choice = choose("Admin menu", options)
        if choice == "Log out":
            return
        _run_action(lambda: _admin_action(app, choice))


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


def _shipper_action(session: Session, app, choice: str) -> None:
    if choice == "Post shipment":
        saved = app.shipments.post_shipment(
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
    if choice == "List my shipments":
        _print_shipments(app.shipments.list_shipments(session.user_id))
        return
    if choice == "Find matches":
        shipment_id = _ask_id("Shipment id")
        _print_matches(app.matching.matches_for_shipment(shipment_id))
        return
    if choice == "Hold a match":
        shipment_id = _ask_id("Shipment id")
        trip_id = _ask_id("Trip id")
        booking = app.booking.hold(session.user_id, shipment_id, trip_id)
        print(f"Booking {booking.id} held until {booking.hold_expires_at}")
        return
    if choice == "Confirm booking":
        booking = app.booking.confirm(session.user_id, _ask_id("Booking id"))
        print(f"Booking {booking.id} confirmed")
        return
    if choice == "Show contacts":
        _print_contacts(app.booking.shared_contacts(session.user_id, _ask_id("Booking id")))
        return
    if choice == "Show OTPs":
        pickup_otp, delivery_otp = app.tracking.otps_for_shipper(
            session.user_id,
            _ask_id("Booking id"),
        )
        print(f"Pickup OTP {pickup_otp}")
        print(f"Delivery OTP {delivery_otp}")
        return
    if choice == "Show tracking":
        _print_history(app.tracking.history(session.user_id, _ask_id("Booking id")))
        return
    if choice == "Rate provider":
        rating = app.ratings.rate(
            session.user_id,
            _ask_id("Booking id"),
            int(ask_parsed("Score 1-5", _parse_score)),
        )
        print(f"Saved rating {rating.score}")
        return
    _print_notifications(app.delays.notifications_for(session.user_id))


def _provider_action(session: Session, app, choice: str) -> None:
    provider_id = session.user_id
    fleet = app.fleet
    trips = app.trips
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
    if choice == "List trips":
        _print_trips(trips.list_trips(provider_id))
        return
    if choice == "Return loads":
        _print_matches(app.matching.return_loads_for_trip(_ask_id("Trip id")))
        return
    if choice == "Consolidate trip":
        plan = app.consolidation.consolidate(_ask_id("Trip id"))
        print(f"Shipments {plan.shipment_ids} total {plan.total_weight_kg} kg")
        for reason in plan.reasons:
            print(f"- {reason}")
        return
    if choice == "Show contacts":
        _print_contacts(app.booking.shared_contacts(provider_id, _ask_id("Booking id")))
        return
    if choice == "Rate shipper":
        rating = app.ratings.rate(
            provider_id,
            _ask_id("Booking id"),
            int(ask_parsed("Score 1-5", _parse_score)),
        )
        print(f"Saved rating {rating.score}")
        return
    if choice == "Performance":
        performance = app.ratings.provider_performance(provider_id)
        print(
            f"Average rating {performance.average_rating} from "
            f"{performance.rating_count} ratings, "
            f"{performance.completed_trips} completed trips"
        )
        return
    _print_notifications(app.delays.notifications_for(provider_id))


def _driver_action(session: Session, app, choice: str) -> None:
    if choice == "Show my licence":
        licence = app.fleet.driver_licence_for_self(session.user_id)
        print(
            f"Licence {licence.licence_number} ({licence.licence_type}) "
            f"expires {licence.expiry_date} and is {licence.status}"
        )
        return
    if choice == "List my bookings":
        _print_bookings(app.bookings.list_for_driver(session.user_id))
        return
    if choice == "Enter pickup OTP":
        app.tracking.confirm_pickup(
            session.user_id,
            _ask_id("Booking id"),
            str(ask_parsed("Pickup OTP", lambda value: require_text(value, "Pickup OTP"))),
        )
        print("Pickup recorded")
        return
    if choice == "Enter delivery OTP":
        app.tracking.confirm_delivery(
            session.user_id,
            _ask_id("Booking id"),
            str(ask_parsed("Delivery OTP", lambda value: require_text(value, "Delivery OTP"))),
        )
        print("Delivery recorded")
        return
    if choice == "Report delay":
        trip = app.delays.report_delay(
            session.user_id,
            _ask_id("Trip id"),
            int(ask_parsed("Delay minutes", lambda value: require_whole_number(value, "Delay minutes"))),
        )
        print(f"Trip {trip.id} delay is now {trip.delay_minutes} minutes")
        return
    if choice == "Show contacts":
        _print_contacts(app.booking.shared_contacts(session.user_id, _ask_id("Booking id")))
        return
    if choice == "Show tracking":
        _print_history(app.tracking.history(session.user_id, _ask_id("Booking id")))
        return
    _print_notifications(app.delays.notifications_for(session.user_id))


def _admin_action(app, choice: str) -> None:
    verification = app.verification
    if choice == "List pending documents":
        _print_pending(verification)
        return
    if choice == "Send expiry alerts":
        sent = app.expiry.send_alerts()
        print(f"Sent {len(sent)} expiry alerts")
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


def _print_pending(verification) -> None:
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
            f"{shipment.pickup_location} to {shipment.drop_location}, "
            f"{shipment.status}"
        )


def _print_matches(matches) -> None:
    if not matches:
        print("No matches")
        return
    for match in matches:
        print(
            f"Trip {match.trip_id} shipment {match.shipment_id} "
            f"{match.registration_number} cost {match.estimated_cost} "
            f"pickup {match.earliest_pickup.strftime('%Y-%m-%d %H:%M')} "
            f"utilisation {match.utilisation}"
        )
        for reason in match.reasons:
            print(f"  - {reason}")


def _print_contacts(contacts) -> None:
    print(f"Shipper {contacts.shipper_name} {contacts.shipper_phone}")
    print(f"Driver {contacts.driver_name} {contacts.driver_phone}")
    print(f"Vehicle {contacts.registration_number}")
    print(
        f"{contacts.goods} {contacts.weight_kg} kg "
        f"{contacts.pickup_location} to {contacts.drop_location} "
        f"pickup {contacts.earliest_pickup.strftime('%Y-%m-%d %H:%M')}"
    )


def _print_history(events) -> None:
    if not events:
        print("No tracking history")
        return
    for event in events:
        print(f"{event.event_type}: {event.detail}")


def _print_notifications(notifications) -> None:
    if not notifications:
        print("No notifications")
        return
    for notification in notifications:
        print(notification.message)


def _print_bookings(bookings) -> None:
    if not bookings:
        print("No bookings")
        return
    for booking in bookings:
        print(f"Booking {booking.id} shipment {booking.shipment_id} {booking.status}")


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
            f"{trip.origin} to {trip.drop_point}, {trip.status}, "
            f"delay {trip.delay_minutes}"
        )


def _location_names() -> tuple[str, ...]:
    return tuple(location.name for location in LOCATIONS)


def _ask_id(label: str) -> int:
    return int(ask_parsed(label, _parse_id))


def _parse_id(value: str) -> int:
    if not value.isdigit():
        raise ValidationError("Id must be a number")
    return int(value)


def _parse_score(value: str) -> int:
    if not value.isdigit():
        raise ValidationError("Score must be a number")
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
