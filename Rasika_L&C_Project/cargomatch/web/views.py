from datetime import datetime

from cargomatch.formatting import moment_label, pickup_option_label, route_label
from cargomatch.models.booking import Booking, BookingOverview, Match, SharedContacts
from cargomatch.models.fleet import (
    Driver,
    DriverLicence,
    PendingLicence,
    PendingVehicleDocument,
    Vehicle,
    VehicleDocument,
)
from cargomatch.models.join_request import JoinRequestOverview
from cargomatch.models.notification import Notification
from cargomatch.models.pricing import PickupChoices, PickupOption, PriceBreakdown
from cargomatch.models.rating import ProviderPerformance
from cargomatch.models.shipment import Shipment
from cargomatch.models.tracking import TripEvent
from cargomatch.models.trip import Trip
from cargomatch.models.user import Session


def moment(value: datetime | None) -> str:
    if value is None:
        return ""
    return moment_label(value)


def user_view(session: Session) -> dict:
    return {"name": session.name, "phone": session.phone, "role": session.role}


def shipment_view(shipment: Shipment) -> dict:
    return {
        "id": shipment.id,
        "goods": shipment.goods,
        "weight_kg": str(shipment.weight_kg),
        "handling_type": shipment.handling_type,
        "pickup_location": shipment.pickup_location,
        "drop_location": shipment.drop_location,
        "route": route_label(shipment.pickup_location, shipment.drop_location),
        "pickup_window_start": moment(shipment.pickup_window_start),
        "pickup_window_end": moment(shipment.pickup_window_end),
        "status": shipment.status,
    }


def trip_view(trip: Trip, vehicle: str = "", driver: str = "") -> dict:
    return {
        "id": trip.id,
        "route": route_label(trip.origin, trip.drop_point),
        "arrival_time": moment(trip.arrival_time),
        "unload_minutes": trip.unload_minutes,
        "delay_minutes": trip.delay_minutes,
        "status": trip.status,
        "vehicle": vehicle,
        "driver": driver,
    }


def match_view(match: Match, shipment: Shipment) -> dict:
    return {
        "trip_id": match.trip_id,
        "shipment_id": match.shipment_id,
        "vehicle": match.registration_number,
        "vehicle_type": match.vehicle_type,
        "driver_name": match.driver_name,
        "goods": shipment.goods,
        "weight_kg": str(shipment.weight_kg),
        "route": route_label(shipment.pickup_location, shipment.drop_location),
        "estimated_cost": str(match.estimated_cost),
        "earliest_pickup": moment(match.earliest_pickup),
        "detour_km": str(match.detour_km),
        "utilisation": str(match.utilisation),
        "reasons": list(match.reasons),
        "price": price_view(match.price),
    }


def offer_view(match: Match, choices: PickupChoices, shipment: Shipment) -> dict:
    view = match_view(match, shipment)
    view["standard"] = option_view(choices.standard)
    view["exact"] = option_view(choices.exact) if choices.exact else None
    view["exact_note"] = choices.exact_note
    return view


def option_view(option: PickupOption) -> dict:
    return {
        "kind": option.kind,
        "label": pickup_option_label(option.kind),
        "pickup_time": moment(option.pickup_time),
        "price": price_view(option.price),
    }


def price_view(price: PriceBreakdown) -> dict:
    return {
        "base": str(price.base),
        "distance": str(price.distance),
        "weight": str(price.weight),
        "vehicle_type": str(price.vehicle_type),
        "outskirts": str(price.outskirts),
        "exact_time_surcharge": str(price.exact_time_surcharge),
        "total": str(price.total),
    }


def booking_view(booking: Booking) -> dict:
    return {
        "id": booking.id,
        "trip_id": booking.trip_id,
        "shipment_id": booking.shipment_id,
        "status": booking.status,
        "hold_expires_at": moment(booking.hold_expires_at),
        "estimated_cost": str(booking.estimated_cost),
        "earliest_pickup": moment(booking.earliest_pickup),
        "pickup_option": booking.pickup_option,
        "pickup_label": pickup_option_label(booking.pickup_option),
        "driver_response": booking.driver_response,
        "response_due_at": moment(booking.response_due_at),
    }


def overview_view(overview: BookingOverview) -> dict:
    view = booking_view(overview.booking)
    view["shipment"] = shipment_view(overview.shipment)
    view["vehicle"] = overview.registration_number
    view["vehicle_type"] = overview.vehicle_type
    view["driver_name"] = overview.driver_name
    view["progress"] = progress_of(overview.booking, overview.shipment)
    return view


def progress_of(booking: Booking, shipment: Shipment) -> str:
    if booking.status == "completed":
        return "delivered"
    if booking.status != "confirmed":
        return ""
    if not booking.accepted:
        return "confirmed"
    if shipment.status in {"picked_up", "in_transit"}:
        return "picked_up"
    return "accepted"


def join_request_view(overview: JoinRequestOverview) -> dict:
    return {
        "id": overview.invite.id,
        "provider_name": overview.provider_name,
        "business_name": overview.business_name,
        "driver_name": overview.driver_name,
        "driver_phone": overview.driver_phone,
    }


def contacts_view(contacts: SharedContacts) -> dict:
    return {
        "shipper_name": contacts.shipper_name,
        "shipper_phone": contacts.shipper_phone,
        "driver_name": contacts.driver_name,
        "driver_phone": contacts.driver_phone,
        "vehicle": contacts.registration_number,
        "goods": contacts.goods,
        "weight_kg": str(contacts.weight_kg),
        "route": route_label(contacts.pickup_location, contacts.drop_location),
        "earliest_pickup": moment(contacts.earliest_pickup),
        "pickup_label": pickup_option_label(contacts.pickup_option),
    }


def event_view(event: TripEvent) -> dict:
    return {
        "event_type": event.event_type,
        "detail": event.detail,
        "created_at": moment(event.created_at),
    }


def notification_view(notification: Notification) -> dict:
    return {
        "id": notification.id,
        "message": notification.message,
        "is_read": notification.is_read,
        "created_at": moment(notification.created_at),
    }


def vehicle_view(vehicle: Vehicle, documents: list[VehicleDocument]) -> dict:
    return {
        "registration_number": vehicle.registration_number,
        "vehicle_type": vehicle.vehicle_type,
        "capacity_kg": str(vehicle.capacity_kg),
        "documents": [document_view(document) for document in documents],
    }


def document_view(document: VehicleDocument) -> dict:
    return {
        "document_type": document.document_type,
        "document_number": document.document_number,
        "expiry_date": document.expiry_date.isoformat(),
        "status": document.status,
    }


def driver_view(driver: Driver, licence: DriverLicence | None) -> dict:
    return {
        "name": driver.name,
        "phone": driver.phone,
        "licence": licence_view(licence) if licence else None,
    }


def licence_view(licence: DriverLicence) -> dict:
    return {
        "licence_number": licence.licence_number,
        "licence_type": licence.licence_type,
        "expiry_date": licence.expiry_date.isoformat(),
        "status": licence.status,
    }


def pending_document_view(document: PendingVehicleDocument) -> dict:
    return {
        "id": document.id,
        "registration_number": document.registration_number,
        "document_type": document.document_type,
        "document_number": document.document_number,
        "expiry_date": document.expiry_date.isoformat(),
        "status": "pending",
    }


def pending_licence_view(licence: PendingLicence) -> dict:
    return {
        "id": licence.id,
        "driver_phone": licence.driver_phone,
        "licence_number": licence.licence_number,
        "licence_type": licence.licence_type,
        "expiry_date": licence.expiry_date.isoformat(),
        "status": "pending",
    }


def performance_view(performance: ProviderPerformance) -> dict:
    return {
        "average_rating": str(performance.average_rating),
        "rating_count": performance.rating_count,
        "completed_trips": performance.completed_trips,
    }
