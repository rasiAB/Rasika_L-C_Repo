from dataclasses import replace

from cargomatch.models.booking import Match
from cargomatch.repositories.shipment_repository import ShipmentRepository


def rank_matches(
    matches: list[Match],
    shipments: ShipmentRepository,
) -> list[Match]:
    ordered = sorted(matches, key=lambda match: _rank_key(match, shipments))
    return [
        _with_rank_reasons(match, index + 1, shipments)
        for index, match in enumerate(ordered)
    ]


def _rank_key(match: Match, shipments: ShipmentRepository) -> tuple:
    slack = _deadline_slack_minutes(match, shipments)
    return (
        match.estimated_cost,
        match.earliest_pickup,
        -match.utilisation,
        slack,
    )


def _deadline_slack_minutes(match: Match, shipments: ShipmentRepository) -> float:
    shipment = shipments.find_by_id(match.shipment_id)
    slack = shipment.pickup_window_end - match.earliest_pickup
    return slack.total_seconds() / 60


def _with_rank_reasons(
    match: Match,
    position: int,
    shipments: ShipmentRepository,
) -> Match:
    reasons = match.reasons + (
        f"rank {position}",
        f"estimated cost {match.estimated_cost}",
        f"earliest pickup {match.earliest_pickup.strftime('%Y-%m-%d %H:%M')}",
        f"utilisation {match.utilisation}",
        f"deadline slack {int(_deadline_slack_minutes(match, shipments))} minutes",
    )
    return replace(match, reasons=reasons)
