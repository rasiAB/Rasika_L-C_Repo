import secrets

from cargomatch.models.user import Session
from cargomatch.web.errors import SignInRequired

_TOKEN_BYTES = 32


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def open(self, session: Session) -> str:
        token = secrets.token_urlsafe(_TOKEN_BYTES)
        self._sessions[token] = session
        return token

    def find(self, token: str) -> Session:
        session = self._sessions.get(token)
        if session is None:
            raise SignInRequired()
        return session

    def close(self, token: str) -> None:
        self._sessions.pop(token, None)
