from dataclasses import dataclass
from datetime import datetime


@dataclass
class Notification:
    id: int
    user_id: int
    message: str
    is_read: bool = False
    created_at: datetime | None = None
