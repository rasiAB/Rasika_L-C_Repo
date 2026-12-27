import hashlib
import hmac
import secrets

_ITERATIONS = 120_000


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_hex(16)
    return _digest(password, salt), salt


def password_matches(password: str, password_hash: str, salt: str) -> bool:
    candidate = _digest(password, salt)
    return hmac.compare_digest(candidate, password_hash)


def _digest(password: str, salt: str) -> str:
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _ITERATIONS,
    )
    return hashed.hex()
