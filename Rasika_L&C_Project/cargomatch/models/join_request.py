from dataclasses import dataclass

JOIN_PENDING = "pending"
JOIN_ACCEPTED = "accepted"
JOIN_DECLINED = "declined"


@dataclass
class JoinRequest:
    id: int
    provider_id: int
    driver_id: int
    status: str = JOIN_PENDING


@dataclass(frozen=True)
class JoinRequestOverview:
    invite: JoinRequest
    provider_name: str
    business_name: str
    driver_name: str
    driver_phone: str
