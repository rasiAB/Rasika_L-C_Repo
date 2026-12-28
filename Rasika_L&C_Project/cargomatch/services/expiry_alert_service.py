from collections.abc import Callable
from datetime import date, timedelta

from cargomatch.models.notification import Notification
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from config import EXPIRY_ALERT_DAYS


class ExpiryAlertService:
    def __init__(
        self,
        documents: DocumentRepository,
        fleet: FleetRepository,
        notifications: NotificationRepository,
        clock: Callable[[], date],
    ) -> None:
        self._documents = documents
        self._fleet = fleet
        self._notifications = notifications
        self._clock = clock

    def send_alerts(self) -> list[Notification]:
        today = self._clock()
        horizon = today + timedelta(days=EXPIRY_ALERT_DAYS)
        sent = []
        for document in self._documents.list_vehicle_documents_all():
            if document.expiry_date > horizon:
                continue
            vehicle = self._fleet.find_vehicle_by_id(document.vehicle_id)
            sent.append(
                self._notify(
                    vehicle.provider_id,
                    (
                        f"{document.document_type} for {vehicle.registration_number} "
                        f"expires on {document.expiry_date.isoformat()}."
                    ),
                )
            )
        for licence in self._documents.list_licences():
            if licence.expiry_date > horizon:
                continue
            driver = self._fleet.find_driver_by_id(licence.driver_id)
            sent.append(
                self._notify(
                    driver.provider_id or driver.user_id,
                    (
                        f"Licence for driver {driver.phone} "
                        f"expires on {licence.expiry_date.isoformat()}."
                    ),
                )
            )
        return sent

    def _notify(self, user_id: int, message: str) -> Notification:
        return self._notifications.save(
            Notification(id=0, user_id=user_id, message=message)
        )
