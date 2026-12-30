from datetime import datetime

from cargomatch.errors import EligibilityError, ValidationError
from cargomatch.formatting import moment_label, pickup_option_label
from cargomatch.models.booking import Booking, Match
from cargomatch.models.pricing import (
    EXACT,
    PICKUP_OPTIONS,
    STANDARD,
    PickupChoices,
    PickupOption,
    PickupRequest,
)
from cargomatch.models.shipment import Shipment
from cargomatch.services.pricing import with_exact_time_surcharge
from cargomatch.services.validation import require_choice, require_datetime

NO_BUFFER_WARNING = "Exact time has no delay buffer, so any delay can make the truck late."


def preferred_time(value: str, window_start: datetime, window_end: datetime) -> datetime | None:
    if not value.strip():
        return None
    chosen = require_datetime(value, "Preferred pickup time")
    if not window_start <= chosen <= window_end:
        raise ValidationError("Preferred pickup time must be inside the pickup window")
    return chosen


def pickup_choices(match: Match, preferred: datetime | None) -> PickupChoices:
    standard = PickupOption(STANDARD, match.earliest_pickup, match.price)
    if preferred is None:
        return PickupChoices(standard)
    wanted = moment_label(preferred)
    if preferred < match.unbuffered_reach_time:
        reachable = moment_label(match.unbuffered_reach_time)
        note = (
            f"Exact time {wanted} is not reachable. "
            f"The truck can arrive at {reachable} at the earliest."
        )
        return PickupChoices(standard, exact_note=note)
    if preferred >= match.earliest_pickup:
        standard_time = moment_label(match.earliest_pickup)
        note = f"Standard pickup at {standard_time} already covers {wanted}."
        return PickupChoices(standard, exact_note=note)
    exact = PickupOption(EXACT, preferred, with_exact_time_surcharge(match.price))
    return PickupChoices(standard, exact, NO_BUFFER_WARNING)


def chosen_option(match: Match, shipment: Shipment, request: PickupRequest) -> PickupOption:
    kind = require_choice(request.kind, "Pickup option", PICKUP_OPTIONS)
    if kind == STANDARD:
        return pickup_choices(match, None).standard
    preferred = preferred_time(
        request.exact_time,
        shipment.pickup_window_start,
        shipment.pickup_window_end,
    )
    if preferred is None:
        raise ValidationError("Preferred pickup time is required for exact time")
    choices = pickup_choices(match, preferred)
    if choices.exact is None:
        raise EligibilityError(choices.exact_note)
    return choices.exact


def ensure_still_possible(booking: Booking, match: Match) -> None:
    if booking.pickup_option == EXACT and match.unbuffered_reach_time > booking.earliest_pickup:
        raise EligibilityError(
            f"Exact pickup at {moment_label(booking.earliest_pickup)} is no longer reachable"
        )


def booking_summary(booking: Booking) -> str:
    return (
        f"{pickup_option_label(booking.pickup_option)} pickup at "
        f"{moment_label(booking.earliest_pickup)}, price {booking.estimated_cost}"
    )
