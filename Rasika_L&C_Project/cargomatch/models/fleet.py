from dataclasses import dataclass
from datetime import date
from decimal import Decimal

PENDING = "pending"
VERIFIED = "verified"
REJECTED = "rejected"

VEHICLE_DOCUMENT_TYPES = (
    "registration",
    "insurance",
    "fitness",
    "permit",
    "pollution",
)

VEHICLE_TYPES = (
    "open",
    "closed",
    "refrigerated",
    "trailer",
)

LICENCE_TYPES = (
    "LMV",
    "HMV",
    "HGMV",
    "HPMV",
)


@dataclass
class Vehicle:
    id: int
    provider_id: int
    registration_number: str
    vehicle_type: str
    capacity_kg: Decimal


@dataclass
class Driver:
    user_id: int
    provider_id: int
    name: str
    phone: str


@dataclass
class VehicleDocument:
    id: int
    vehicle_id: int
    document_type: str
    document_number: str
    expiry_date: date
    status: str


@dataclass
class DriverLicence:
    id: int
    driver_id: int
    licence_number: str
    licence_type: str
    expiry_date: date
    status: str


@dataclass(frozen=True)
class NewVehicle:
    registration_number: str
    vehicle_type: str
    capacity_kg: str


@dataclass(frozen=True)
class NewDriver:
    name: str
    phone: str
    password: str


@dataclass(frozen=True)
class VehicleDocumentDetails:
    registration_number: str
    document_type: str
    document_number: str
    expiry_date: str


@dataclass(frozen=True)
class LicenceDetails:
    driver_phone: str
    licence_number: str
    licence_type: str
    expiry_date: str


@dataclass(frozen=True)
class PendingVehicleDocument:
    id: int
    registration_number: str
    document_type: str
    document_number: str
    expiry_date: date


@dataclass(frozen=True)
class PendingLicence:
    id: int
    driver_phone: str
    licence_number: str
    licence_type: str
    expiry_date: date
