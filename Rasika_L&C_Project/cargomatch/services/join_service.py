import logging

from cargomatch.errors import EligibilityError, ForbiddenError, NotFoundError
from cargomatch.models.fleet import Driver
from cargomatch.models.join_request import JOIN_PENDING, JoinRequest, JoinRequestOverview
from cargomatch.models.notification import Notification
from cargomatch.models.user import PROVIDER
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.join_request_repository import JoinRequestRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.validation import require_phone

logger = logging.getLogger(__name__)


class JoinService:
    def __init__(
        self,
        users: UserRepository,
        fleet: FleetRepository,
        requests: JoinRequestRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._users = users
        self._fleet = fleet
        self._requests = requests
        self._notifications = notifications

    def invite(self, provider_id: int, driver_phone: str) -> JoinRequest:
        driver = self._registered_driver(require_phone(driver_phone))
        if driver.provider_id == provider_id:
            raise EligibilityError("This driver already works with you")
        if driver.provider_id is not None:
            raise EligibilityError("This driver already works with another provider")
        pending = self._requests.list_pending_for_driver(driver.user_id)
        if any(request.provider_id == provider_id for request in pending):
            raise EligibilityError("A join request is already waiting for this driver")
        saved = self._requests.save(JoinRequest(0, provider_id, driver.user_id))
        business = self._users.business_name(provider_id, PROVIDER)
        self._notify(driver.user_id, f"{business} invited you to join as a driver.")
        logger.info("Provider %s invited driver %s", provider_id, driver.user_id)
        return saved

    def accept(self, driver_id: int, request_id: int) -> JoinRequest:
        request = self._open_request(driver_id, request_id)
        if not self._requests.accept(request):
            raise EligibilityError("You already work with a provider")
        driver = self._fleet.find_driver_by_id(driver_id)
        self._notify(request.provider_id, f"Driver {driver.name} accepted your join request.")
        logger.info("Driver %s joined provider %s", driver_id, request.provider_id)
        return self._requests.find_by_id(request.id)

    def decline(self, driver_id: int, request_id: int) -> JoinRequest:
        request = self._open_request(driver_id, request_id)
        declined = self._requests.decline(request.id)
        driver = self._fleet.find_driver_by_id(driver_id)
        self._notify(request.provider_id, f"Driver {driver.name} declined your join request.")
        return declined

    def received(self, driver_id: int) -> list[JoinRequestOverview]:
        return [self._overview(item) for item in self._requests.list_pending_for_driver(driver_id)]

    def sent(self, provider_id: int) -> list[JoinRequestOverview]:
        pending = self._requests.list_pending_for_provider(provider_id)
        return [self._overview(item) for item in pending]

    def _registered_driver(self, phone: str) -> Driver:
        try:
            return self._fleet.find_driver_by_phone(phone)
        except NotFoundError as error:
            raise EligibilityError("No registered driver has this phone number") from error

    def _open_request(self, driver_id: int, request_id: int) -> JoinRequest:
        request = self._requests.find_by_id(request_id)
        if request.driver_id != driver_id:
            raise ForbiddenError("You can answer only your own join requests")
        if request.status != JOIN_PENDING:
            raise EligibilityError("This join request is no longer open")
        return request

    def _overview(self, request: JoinRequest) -> JoinRequestOverview:
        provider = self._users.find_by_id(request.provider_id)
        driver = self._fleet.find_driver_by_id(request.driver_id)
        return JoinRequestOverview(
            invite=request,
            provider_name=provider.name,
            business_name=self._users.business_name(provider.id, PROVIDER),
            driver_name=driver.name,
            driver_phone=driver.phone,
        )

    def _notify(self, user_id: int, message: str) -> None:
        self._notifications.save(Notification(id=0, user_id=user_id, message=message))
