from cargomatch.errors import NotFoundError
from cargomatch.models.booking import BookingOverview
from cargomatch.models.fleet import (
    Driver,
    DriverLicence,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.trip import NewTrip, Trip
from cargomatch.models.user import PROVIDER, Session
from cargomatch.web.fields import Fields
from cargomatch.web.routes import Route, done, routes_for
from cargomatch.web.views import (
    contacts_view,
    driver_view,
    join_request_view,
    match_view,
    overview_view,
    performance_view,
    shipment_view,
    trip_view,
    vehicle_view,
)


class ProviderRoutes:
    def __init__(self, app) -> None:
        self._app = app

    def routes(self) -> dict[str, Route]:
        return routes_for(
            PROVIDER,
            {
                "vehicles": self._vehicles,
                "add-vehicle": self._add_vehicle,
                "drivers": self._drivers,
                "invite-driver": self._invite_driver,
                "store-document": self._store_document,
                "bookings": self._bookings,
                "trips": self._trips,
                "post-trip": self._post_trip,
                "return-loads": self._return_loads,
                "consolidate": self._consolidate,
                "performance": self._performance,
            },
        )

    def _vehicles(self, session: Session, fields: Fields) -> dict:
        fleet = self._app.fleet
        return {
            "vehicles": [
                vehicle_view(
                    vehicle,
                    fleet.vehicle_documents(session.user_id, vehicle.registration_number),
                )
                for vehicle in fleet.list_vehicles(session.user_id)
            ]
        }

    def _add_vehicle(self, session: Session, fields: Fields) -> dict:
        vehicle = self._app.fleet.add_vehicle(
            session.user_id,
            NewVehicle(
                fields.text("registration_number"),
                fields.text("vehicle_type"),
                fields.text("capacity_kg"),
            ),
        )
        return done(f"Vehicle {vehicle.registration_number} added")

    def _drivers(self, session: Session, fields: Fields) -> dict:
        jobs = self._current_jobs(session)
        drivers = []
        for driver in self._app.fleet.list_drivers(session.user_id):
            view = driver_view(driver, self._licence_of(session, driver))
            view["current_jobs"] = jobs.get(driver.user_id, [])
            drivers.append(view)
        invites = self._app.joins.sent(session.user_id)
        return {
            "drivers": drivers,
            "invites": [join_request_view(invite) for invite in invites],
        }

    def _current_jobs(self, session: Session) -> dict[int, list[dict]]:
        drivers = {
            trip.id: trip.driver_id
            for trip in self._app.trips.list_trips(session.user_id)
        }
        jobs: dict[int, list[dict]] = {}
        for overview in self._app.booking.bookings_for(session):
            booking = overview.booking
            if booking.status == "confirmed":
                jobs.setdefault(drivers[booking.trip_id], []).append(overview_view(overview))
        return jobs

    def _invite_driver(self, session: Session, fields: Fields) -> dict:
        self._app.joins.invite(session.user_id, fields.text("phone"))
        return done("Join request sent")

    def _bookings(self, session: Session, fields: Fields) -> dict:
        overviews = self._app.booking.bookings_for(session)
        performance = self._app.ratings.provider_performance(session.user_id)
        return {
            "performance": performance_view(performance),
            "bookings": [
                self._card(session, overview)
                for overview in reversed(overviews)
                if overview.booking.status in {"confirmed", "completed"}
            ],
        }

    def _card(self, session: Session, overview: BookingOverview) -> dict:
        card = overview_view(overview)
        booking = overview.booking
        card.update(contacts=None, rating=None)
        if booking.status == "confirmed" and booking.accepted:
            contacts = self._app.booking.shared_contacts(session.user_id, booking.id)
            card["contacts"] = contacts_view(contacts)
        if booking.status == "completed":
            card["rating"] = self._app.ratings.score_given(session.user_id, booking.id)
        return card

    def _store_document(self, session: Session, fields: Fields) -> dict:
        document = self._app.fleet.save_vehicle_document(
            session.user_id,
            VehicleDocumentDetails(
                fields.text("registration_number"),
                fields.text("document_type"),
                fields.text("document_number"),
                fields.text("expiry_date"),
            ),
        )
        return done(f"{document.document_type.capitalize()} document saved as {document.status}")

    def _trips(self, session: Session, fields: Fields) -> dict:
        fleet = self._app.fleet
        vehicles = {
            vehicle.id: vehicle.registration_number
            for vehicle in fleet.list_vehicles(session.user_id)
        }
        drivers = {
            driver.user_id: driver.name
            for driver in fleet.list_drivers(session.user_id)
        }
        return {
            "trips": [
                trip_view(
                    trip,
                    vehicles.get(trip.vehicle_id, ""),
                    drivers.get(trip.driver_id, ""),
                )
                for trip in self._app.trips.list_trips(session.user_id)
            ]
        }

    def _post_trip(self, session: Session, fields: Fields) -> dict:
        trip = self._app.trips.post_trip(
            session.user_id,
            NewTrip(
                registration_number=fields.text("registration_number"),
                driver_phone=fields.text("driver_phone"),
                origin=fields.text("origin"),
                drop_point=fields.text("drop_point"),
                arrival_time=fields.moment("arrival_time"),
                unload_minutes=str(fields.number("unload_minutes")),
            ),
        )
        return done(f"Trip {trip.id} posted")

    def _return_loads(self, session: Session, fields: Fields) -> dict:
        trip = self._own_trip(session, fields)
        matching = self._app.matching
        return {
            "matches": [
                match_view(match, matching.shipment_for(match.shipment_id))
                for match in matching.return_loads_for_trip(trip.id)
            ]
        }

    def _consolidate(self, session: Session, fields: Fields) -> dict:
        trip = self._own_trip(session, fields)
        plan = self._app.consolidation.consolidate(trip.id)
        matching = self._app.matching
        return {
            "shipments": [
                shipment_view(matching.shipment_for(shipment_id))
                for shipment_id in plan.shipment_ids
            ],
            "total_weight_kg": str(plan.total_weight_kg),
            "reasons": list(plan.reasons),
        }

    def _performance(self, session: Session, fields: Fields) -> dict:
        performance = self._app.ratings.provider_performance(session.user_id)
        return {"performance": performance_view(performance)}

    def _own_trip(self, session: Session, fields: Fields) -> Trip:
        return self._app.trips.owned_trip(session.user_id, fields.number("trip_id"))

    def _licence_of(self, session: Session, driver: Driver) -> DriverLicence | None:
        try:
            return self._app.fleet.driver_licence(session.user_id, driver.phone)
        except NotFoundError:
            return None
