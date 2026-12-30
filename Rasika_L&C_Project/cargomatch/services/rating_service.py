from decimal import Decimal

from cargomatch.errors import DuplicateError, EligibilityError, ForbiddenError, NotFoundError, ValidationError
from cargomatch.models.rating import ProviderPerformance, Rating
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.rating_repository import RatingRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository


class RatingService:
    def __init__(
        self,
        bookings: BookingRepository,
        shipments: ShipmentRepository,
        trips: TripRepository,
        ratings: RatingRepository,
    ) -> None:
        self._bookings = bookings
        self._shipments = shipments
        self._trips = trips
        self._ratings = ratings

    def rate(self, rater_id: int, booking_id: int, score: int) -> Rating:
        if score < 1 or score > 5:
            raise ValidationError("Score must be between 1 and 5")
        booking = self._bookings.find_by_id(booking_id)
        if booking.status != "completed":
            raise EligibilityError("Ratings are allowed only after delivery")
        shipment = self._shipments.find_by_id(booking.shipment_id)
        trip = self._trips.find_by_id(booking.trip_id)
        ratee_id = self._ratee_for(rater_id, shipment.shipper_id, trip.provider_id)
        try:
            self._ratings.find_by_booking_and_rater(booking_id, rater_id)
        except NotFoundError:
            return self._ratings.save(
                Rating(
                    id=0,
                    booking_id=booking_id,
                    rater_id=rater_id,
                    ratee_id=ratee_id,
                    score=score,
                )
            )
        raise DuplicateError("Rating", str(booking_id))

    def score_given(self, rater_id: int, booking_id: int) -> int | None:
        try:
            return self._ratings.find_by_booking_and_rater(booking_id, rater_id).score
        except NotFoundError:
            return None

    def provider_performance(self, provider_id: int) -> ProviderPerformance:
        ratings = self._ratings.list_for_ratee(provider_id)
        completed = self._bookings.list_completed_for_provider(provider_id)
        if ratings:
            total = sum(rating.score for rating in ratings)
            average = (Decimal(total) / Decimal(len(ratings))).quantize(Decimal("0.01"))
        else:
            average = Decimal("0.00")
        return ProviderPerformance(
            provider_id=provider_id,
            average_rating=average,
            completed_trips=len({booking.trip_id for booking in completed}),
            rating_count=len(ratings),
        )

    def _ratee_for(self, rater_id: int, shipper_id: int, provider_id: int) -> int:
        if rater_id == shipper_id:
            return provider_id
        if rater_id == provider_id:
            return shipper_id
        raise ForbiddenError("Only the shipper and provider can rate this booking")
