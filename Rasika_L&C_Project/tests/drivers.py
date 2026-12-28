from cargomatch.models.fleet import Driver, DriverLicence, LicenceDetails, NewDriver
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService


def add_linked_driver(fleet: FleetService, provider_id: int, details: NewDriver) -> Driver:
    users = fleet._users
    session = AuthService(users).register_driver(details)
    users.link_driver(session.user_id, provider_id)
    return fleet._fleet.find_driver_by_id(session.user_id)


def save_driver_licence(fleet: FleetService, phone: str, details: LicenceDetails) -> DriverLicence:
    driver = fleet._fleet.find_driver_by_phone(phone)
    return fleet.save_licence(driver.user_id, details)


def accept_delivery(bookings, booking_id: int):
    return bookings.respond(booking_id, "accepted", "confirmed")
