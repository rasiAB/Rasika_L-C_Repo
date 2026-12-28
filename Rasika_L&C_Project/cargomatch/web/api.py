import logging
from dataclasses import dataclass
from http import HTTPStatus

from cargomatch.errors import CargoMatchError, ValidationError
from cargomatch.models.fleet import NewDriver
from cargomatch.models.user import (
    DRIVER,
    PROVIDER,
    SHIPPER,
    NewProvider,
    NewShipper,
    Session,
)
from cargomatch.web.admin_routes import AdminRoutes
from cargomatch.web.driver_routes import DriverRoutes
from cargomatch.web.errors import UnknownRoute, status_for
from cargomatch.web.fields import Fields
from cargomatch.web.provider_routes import ProviderRoutes
from cargomatch.web.routes import Route
from cargomatch.web.sessions import SessionStore
from cargomatch.web.shared_routes import SharedRoutes
from cargomatch.web.shipper_routes import ShipperRoutes
from cargomatch.web.views import user_view

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reply:
    status: HTTPStatus
    body: dict


class Api:
    def __init__(self, app, sessions: SessionStore | None = None) -> None:
        self._app = app
        self._sessions = sessions or SessionStore()
        self._routes = _all_routes(app)

    def handle(self, path: str, token: str, body: dict) -> Reply:
        try:
            return Reply(HTTPStatus.OK, self._dispatch(path, token, Fields(body)))
        except CargoMatchError as error:
            return Reply(status_for(error), {"error": str(error)})
        except Exception:
            logger.exception("Unexpected error on %s", path)
            return Reply(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Something went wrong. Please try again."},
            )

    def _dispatch(self, path: str, token: str, fields: Fields) -> dict:
        if path == "/api/login":
            return self._login(fields)
        if path == "/api/register":
            return self._register(fields)
        session = self._sessions.find(token)
        if path == "/api/logout":
            self._sessions.close(token)
            return {"message": "Logged out"}
        route = self._routes.get(path)
        if route is None:
            raise UnknownRoute()
        return route.run(session, fields)

    def _login(self, fields: Fields) -> dict:
        session = self._app.auth.login(fields.text("phone"), fields.text("password"))
        return self._signed_in(session, f"Logged in as {session.name}")

    def _register(self, fields: Fields) -> dict:
        details = (
            fields.text("name"),
            fields.text("business_name"),
            fields.text("phone"),
            fields.text("password"),
        )
        role = fields.text("role")
        if role == SHIPPER:
            session = self._app.auth.register_shipper(NewShipper(*details))
        elif role == PROVIDER:
            session = self._app.auth.register_provider(NewProvider(*details))
        elif role == DRIVER:
            name, _, phone, password = details
            session = self._app.auth.register_driver(NewDriver(name, phone, password))
        else:
            raise ValidationError("Register as a shipper, a provider or a driver")
        return self._signed_in(session, f"Registered as {session.role}")

    def _signed_in(self, session: Session, message: str) -> dict:
        return {
            "message": message,
            "token": self._sessions.open(session),
            "user": user_view(session),
        }


def _all_routes(app) -> dict[str, Route]:
    groups = (
        SharedRoutes(app),
        ShipperRoutes(app),
        ProviderRoutes(app),
        DriverRoutes(app),
        AdminRoutes(app),
    )
    routes: dict[str, Route] = {}
    for group in groups:
        routes.update(group.routes())
    return routes
