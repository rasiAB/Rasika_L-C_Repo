import logging
from datetime import date, datetime

from cargomatch.console.menus import (
    run_admin_menu,
    run_driver_menu,
    run_provider_menu,
    run_shipper_menu,
)
from cargomatch.console.prompts import ask_parsed, ask_parsed_password, ask_password, choose
from cargomatch.errors import CargoMatchError, FormCancelled, ValidationError
from cargomatch.models.fleet import NewDriver
from cargomatch.models.user import (
    ADMIN,
    DRIVER,
    PROVIDER,
    SHIPPER,
    NewProvider,
    NewShipper,
    Session,
)
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.connection import apply_schema, connect
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.event_repository import EventRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.join_request_repository import JoinRequestRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.rating_repository import RatingRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.auth_service import AuthService
from cargomatch.services.booking_service import BookingService
from cargomatch.services.consolidation_service import ConsolidationService
from cargomatch.services.delay_service import DelayService
from cargomatch.services.delivery_service import DeliveryService
from cargomatch.services.expiry_alert_service import ExpiryAlertService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.hold_service import HoldService
from cargomatch.services.join_service import JoinService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.rating_service import RatingService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.tracking_service import TrackingService
from cargomatch.services.trip_service import TripService
from cargomatch.services.validation import require_password, require_phone, require_text
from cargomatch.services.verification_service import VerificationService
from config import load_admin_account, load_database_settings

logger = logging.getLogger(__name__)

GUEST_OPTIONS = (
    "Register as shipper",
    "Register as provider",
    "Register as driver",
    "Log in",
    "Exit",
)


class App:
    def __init__(
        self,
        auth: AuthService,
        fleet: FleetService,
        shipments: ShipmentService,
        trips: TripService,
        verification: VerificationService,
        matching: MatchingService,
        consolidation: ConsolidationService,
        booking: BookingService,
        tracking: TrackingService,
        delays: DelayService,
        expiry: ExpiryAlertService,
        ratings: RatingService,
        bookings: BookingRepository,
        shipment_repo: ShipmentRepository,
        joins: JoinService,
        deliveries: DeliveryService,
    ) -> None:
        self.joins = joins
        self.deliveries = deliveries
        self.auth = auth
        self.fleet = fleet
        self.shipments = shipments
        self.trips = trips
        self.verification = verification
        self.matching = matching
        self.consolidation = consolidation
        self.booking = booking
        self.tracking = tracking
        self.delays = delays
        self.expiry = expiry
        self.ratings = ratings
        self.bookings = bookings
        self.shipment_repo = shipment_repo


def run() -> None:
    try:
        app, connection = start_app()
    except CargoMatchError as error:
        logger.error("%s", error)
        print(error)
        return
    print("CargoMatch")
    try:
        _guest_loop(app)
    finally:
        connection.close()


def start_app():
    settings = load_database_settings()
    admin = load_admin_account()
    connection = connect(settings)
    apply_schema(connection)
    users = UserRepository(connection)
    fleet_repo = FleetRepository(connection)
    documents = DocumentRepository(connection)
    shipment_repo = ShipmentRepository(connection)
    trip_repo = TripRepository(connection)
    booking_repo = BookingRepository(connection)
    events = EventRepository(connection)
    notifications = NotificationRepository(connection)
    ratings_repo = RatingRepository(connection)
    auth = AuthService(users)
    auth.seed_admin(admin)
    deliveries = DeliveryService(
        trip_repo,
        shipment_repo,
        booking_repo,
        events,
        notifications,
        _now,
    )
    joins = JoinService(users, fleet_repo, JoinRequestRepository(connection), notifications)
    holds = HoldService(booking_repo, shipment_repo, _now, deliveries)
    matching = MatchingService(
        trip_repo,
        shipment_repo,
        fleet_repo,
        documents,
        booking_repo,
        holds,
    )
    app = App(
        auth,
        FleetService(users, fleet_repo, documents),
        ShipmentService(shipment_repo),
        TripService(fleet_repo, documents, trip_repo),
        VerificationService(documents),
        matching,
        ConsolidationService(
            trip_repo,
            shipment_repo,
            fleet_repo,
            booking_repo,
            holds,
            matching,
        ),
        BookingService(
            users,
            fleet_repo,
            trip_repo,
            shipment_repo,
            booking_repo,
            matching,
            holds,
            _now,
            events,
            notifications=notifications,
        ),
        TrackingService(trip_repo, shipment_repo, booking_repo, events),
        DelayService(
            trip_repo,
            shipment_repo,
            booking_repo,
            fleet_repo,
            matching,
            notifications,
        ),
        ExpiryAlertService(documents, fleet_repo, notifications, date.today),
        RatingService(booking_repo, shipment_repo, trip_repo, ratings_repo),
        booking_repo,
        shipment_repo,
        joins,
        deliveries,
    )
    return app, connection


def _guest_loop(app: App) -> None:
    while True:
        choice = choose("Main menu", GUEST_OPTIONS)
        if choice == "Exit":
            print("Goodbye")
            return
        try:
            session = _handle_guest_choice(app, choice)
        except FormCancelled:
            continue
        except CargoMatchError as error:
            print(error)
            continue
        print(f"Logged in as {session.name} ({session.role})")
        _open_role_menu(app, session)
        print("Logged out")


def _handle_guest_choice(app: App, choice: str) -> Session:
    if choice == "Register as shipper":
        return _register_shipper(app.auth)
    if choice == "Register as provider":
        return _register_provider(app.auth)
    if choice == "Register as driver":
        return _register_driver(app.auth)
    return _login(app.auth)


def _register_driver(auth: AuthService) -> Session:
    while True:
        try:
            session = auth.register_driver(
                NewDriver(
                    str(ask_parsed("Name", lambda value: require_text(value, "Name"))),
                    str(ask_parsed("Phone", require_phone)),
                    str(ask_parsed_password("Password", require_password)),
                )
            )
            print("Driver registered")
            return session
        except ValidationError as error:
            print(error)


def _register_shipper(auth: AuthService) -> Session:
    while True:
        try:
            session = auth.register_shipper(
                NewShipper(
                    str(ask_parsed("Name", lambda value: require_text(value, "Name"))),
                    str(ask_parsed("Business name", lambda value: require_text(value, "Business name"))),
                    str(ask_parsed("Phone", require_phone)),
                    str(ask_parsed_password("Password", require_password)),
                )
            )
            print("Shipper registered")
            return session
        except ValidationError as error:
            print(error)


def _register_provider(auth: AuthService) -> Session:
    while True:
        try:
            session = auth.register_provider(
                NewProvider(
                    str(ask_parsed("Name", lambda value: require_text(value, "Name"))),
                    str(ask_parsed("Business name", lambda value: require_text(value, "Business name"))),
                    str(ask_parsed("Phone", require_phone)),
                    str(ask_parsed_password("Password", require_password)),
                )
            )
            print("Provider registered")
            return session
        except ValidationError as error:
            print(error)


def _login(auth: AuthService) -> Session:
    while True:
        try:
            return auth.login(
                str(ask_parsed("Phone", require_phone)),
                ask_password(),
            )
        except ValidationError as error:
            print(error)


def _open_role_menu(app: App, session: Session) -> None:
    if session.role == SHIPPER:
        run_shipper_menu(session, app)
        return
    if session.role == PROVIDER:
        app.expiry.send_alerts()
        run_provider_menu(session, app)
        return
    if session.role == DRIVER:
        run_driver_menu(session, app)
        return
    if session.role == ADMIN:
        app.expiry.send_alerts()
        run_admin_menu(app)


def _now() -> datetime:
    return datetime.now().astimezone()
