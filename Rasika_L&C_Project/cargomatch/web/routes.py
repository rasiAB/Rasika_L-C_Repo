from collections.abc import Callable
from dataclasses import dataclass

from cargomatch.errors import ForbiddenError
from cargomatch.models.user import Session
from cargomatch.web.fields import Fields

Handler = Callable[[Session, Fields], dict]


@dataclass(frozen=True)
class Route:
    roles: tuple[str, ...]
    handler: Handler

    def run(self, session: Session, fields: Fields) -> dict:
        if session.role not in self.roles:
            raise ForbiddenError("Your role cannot use this action")
        return self.handler(session, fields)


def routes_for(role: str, handlers: dict[str, Handler]) -> dict[str, Route]:
    return {
        f"/api/{role}/{name}": Route((role,), handler)
        for name, handler in handlers.items()
    }


def done(message: str, **data: object) -> dict:
    return {"message": message, **data}
