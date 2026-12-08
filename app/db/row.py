from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Link:
    code: str
    url: str
    owner_id: str
    created_at: datetime
    clicks: int
