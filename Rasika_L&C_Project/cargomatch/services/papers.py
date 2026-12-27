from datetime import date

from cargomatch.errors import EligibilityError, NotFoundError
from cargomatch.models.fleet import VEHICLE_DOCUMENT_TYPES, VERIFIED, Driver, Vehicle
from cargomatch.repositories.document_repository import DocumentRepository
from cargomatch.services.fleet_service import is_expired


def ensure_vehicle_ready(documents: DocumentRepository, vehicle: Vehicle) -> None:
    found = {
        document.document_type: document
        for document in documents.list_vehicle_documents(vehicle.id)
    }
    today = date.today()
    for document_type in VEHICLE_DOCUMENT_TYPES:
        if document_type not in found:
            raise EligibilityError(
                f"Vehicle {vehicle.registration_number} is missing {document_type} document"
            )
        document = found[document_type]
        if document.status != VERIFIED:
            raise EligibilityError(
                f"Vehicle {vehicle.registration_number} {document_type} document is not verified"
            )
        if is_expired(document.expiry_date, today):
            raise EligibilityError(
                f"Vehicle {vehicle.registration_number} {document_type} document has expired"
            )


def ensure_driver_ready(documents: DocumentRepository, driver: Driver) -> None:
    try:
        licence = documents.find_licence_by_driver(driver.user_id)
    except NotFoundError as error:
        raise EligibilityError(f"Driver {driver.phone} has no licence on file") from error
    if licence.status != VERIFIED:
        raise EligibilityError(f"Driver {driver.phone} licence is not verified")
    if is_expired(licence.expiry_date, date.today()):
        raise EligibilityError(f"Driver {driver.phone} licence has expired")


def papers_are_ready(
    documents: DocumentRepository,
    vehicle: Vehicle,
    driver: Driver,
) -> bool:
    try:
        ensure_vehicle_ready(documents, vehicle)
        ensure_driver_ready(documents, driver)
    except EligibilityError:
        return False
    return True
