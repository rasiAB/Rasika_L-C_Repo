import logging

from cargomatch.console.menus import (
    run_admin_menu,
    run_driver_menu,
    run_provider_menu,
    run_shipper_menu,
)
from cargomatch.console.prompts import ask_parsed, ask_parsed_password, ask_password, choose
from cargomatch.errors import CargoMatchError, FormCancelled, ValidationError
from cargomatch.models.user import (
    ADMIN,
    DRIVER,
    PROVIDER,
    SHIPPER,
    NewProvider,
    NewShipper,
    Session,
)
from cargomatch.repositories.connection import apply_schema, connect
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.trip_service import TripService
from cargomatch.services.validation import require_password, require_phone, require_text
from cargomatch.services.verification_service import VerificationService
from config import load_admin_account, load_database_settings

logger = logging.getLogger(__name__)

GUEST_OPTIONS = (
    "Register as shipper",
    "Register as provider",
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
    ) -> None:
        self.auth = auth
        self.fleet = fleet
        self.shipments = shipments
        self.trips = trips
        self.verification = verification


def run() -> None:
    try:
        app, connection = _start()
    except CargoMatchError as error:
        logger.error("%s", error)
        print(error)
        return
    print("CargoMatch")
    try:
        _guest_loop(app)
    finally:
        connection.close()


def _start():
    settings = load_database_settings()
    admin = load_admin_account()
    connection = connect(settings)
    apply_schema(connection)
    users = UserRepository(connection)
    fleet_repo = FleetRepository(connection)
    documents = DocumentRepository(connection)
    auth = AuthService(users)
    auth.seed_admin(admin)
    app = App(
        auth,
        FleetService(users, fleet_repo, documents),
        ShipmentService(ShipmentRepository(connection)),
        TripService(fleet_repo, documents, TripRepository(connection)),
        VerificationService(documents),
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
    return _login(app.auth)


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
        run_shipper_menu(session, app.shipments)
        return
    if session.role == PROVIDER:
        run_provider_menu(session, app.fleet, app.trips)
        return
    if session.role == DRIVER:
        run_driver_menu(session, app.fleet)
        return
    if session.role == ADMIN:
        run_admin_menu(app.verification)
