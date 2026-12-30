import logging
from datetime import date

from cargomatch.errors import EligibilityError
from cargomatch.models.fleet import (
    REJECTED,
    VERIFIED,
    DriverLicence,
    PendingLicence,
    PendingVehicleDocument,
    VehicleDocument,
)
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.services.fleet_service import is_expired

logger = logging.getLogger(__name__)


class VerificationService:
    def __init__(self, documents: DocumentRepository) -> None:
        self._documents = documents

    def pending_vehicle_documents(self) -> list[PendingVehicleDocument]:
        return self._documents.list_pending_vehicle_documents()

    def pending_licences(self) -> list[PendingLicence]:
        return self._documents.list_pending_licences()

    def verify_vehicle_document(self, document_id: int) -> VehicleDocument:
        document = self._documents.find_vehicle_document_by_id(document_id)
        self._ensure_unexpired(document.expiry_date, "Vehicle document")
        verified = self._documents.update_vehicle_document_status(document_id, VERIFIED)
        logger.info("Verified vehicle document %s", document_id)
        return verified

    def reject_vehicle_document(self, document_id: int) -> VehicleDocument:
        rejected = self._documents.update_vehicle_document_status(document_id, REJECTED)
        logger.info("Rejected vehicle document %s", document_id)
        return rejected

    def verify_licence(self, licence_id: int) -> DriverLicence:
        licence = self._documents.find_licence_by_id(licence_id)
        self._ensure_unexpired(licence.expiry_date, "Driver licence")
        verified = self._documents.update_licence_status(licence_id, VERIFIED)
        logger.info("Verified driver licence %s", licence_id)
        return verified

    def reject_licence(self, licence_id: int) -> DriverLicence:
        rejected = self._documents.update_licence_status(licence_id, REJECTED)
        logger.info("Rejected driver licence %s", licence_id)
        return rejected

    def _ensure_unexpired(self, expiry_date: date, item: str) -> None:
        if is_expired(expiry_date, date.today()):
            raise EligibilityError(f"{item} has expired and cannot be verified")
