from dataclasses import dataclass

ADMIN = "admin"
SHIPPER = "shipper"
PROVIDER = "provider"
DRIVER = "driver"


@dataclass
class User:
    id: int
    name: str
    phone: str
    password_hash: str
    password_salt: str
    role: str


@dataclass(frozen=True)
class Session:
    user_id: int
    name: str
    phone: str
    role: str


@dataclass(frozen=True)
class NewShipper:
    name: str
    business_name: str
    phone: str
    password: str


@dataclass(frozen=True)
class NewProvider:
    name: str
    business_name: str
    phone: str
    password: str


@dataclass(frozen=True)
class AdminAccount:
    name: str
    phone: str
    password: str
