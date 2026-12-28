import logging

from cargomatch.errors import AuthenticationError, DuplicateError, NotFoundError
from cargomatch.models.fleet import NewDriver
from cargomatch.models.user import (
    ADMIN,
    DRIVER,
    PROVIDER,
    SHIPPER,
    AdminAccount,
    NewProvider,
    NewShipper,
    Session,
    User,
)
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.passwords import hash_password, password_matches
from cargomatch.services.validation import require_password, require_phone, require_text

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def register_shipper(self, details: NewShipper) -> Session:
        user = self._new_user(
            details.name,
            details.phone,
            details.password,
            SHIPPER,
        )
        saved = self._users.save_shipper(
            user,
            require_text(details.business_name, "Business name"),
        )
        logger.info("Registered shipper %s", saved.phone)
        return _session(saved)

    def register_provider(self, details: NewProvider) -> Session:
        user = self._new_user(
            details.name,
            details.phone,
            details.password,
            PROVIDER,
        )
        saved = self._users.save_provider(
            user,
            require_text(details.business_name, "Business name"),
        )
        logger.info("Registered provider %s", saved.phone)
        return _session(saved)

    def register_driver(self, details: NewDriver) -> Session:
        user = self._new_user(details.name, details.phone, details.password, DRIVER)
        saved = self._users.save_driver(user)
        logger.info("Registered driver %s", saved.phone)
        return _session(saved)

    def login(self, phone: str, password: str) -> Session:
        clean_phone = require_phone(phone)
        try:
            user = self._users.find_by_phone(clean_phone)
        except NotFoundError as error:
            raise AuthenticationError() from error
        if not password_matches(password, user.password_hash, user.password_salt):
            logger.info("Failed login for %s", clean_phone)
            raise AuthenticationError()
        logger.info("Logged in %s as %s", user.phone, user.role)
        return _session(user)

    def seed_admin(self, admin: AdminAccount) -> None:
        if self._users.has_admin():
            return
        user = self._new_user(admin.name, admin.phone, admin.password, ADMIN)
        self._users.save_admin(user)
        logger.info("Seeded admin %s", admin.phone)

    def _new_user(self, name: str, phone: str, password: str, role: str) -> User:
        clean_phone = require_phone(phone)
        if self._users.phone_exists(clean_phone):
            raise DuplicateError("Phone", clean_phone)
        password_hash, salt = hash_password(require_password(password))
        return User(
            id=0,
            name=require_text(name, "Name"),
            phone=clean_phone,
            password_hash=password_hash,
            password_salt=salt,
            role=role,
        )


def _session(user: User) -> Session:
    return Session(
        user_id=user.id,
        name=user.name,
        phone=user.phone,
        role=user.role,
    )
