from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Listing:
    source: str
    ext_id: str
    title: str
    url: str
    price: float | None = None
    currency: str = ""
    city: str = ""
    region: str = ""
    category: str = ""
    condition: str = ""
    seller: str = ""
    is_business: bool = False
    description: str = ""
    images: list[str] = field(default_factory=list)
    published_at: str = ""
    raw: dict | None = None

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.ext_id}"

    def to_row(self) -> dict:
        d = asdict(self)
        d["uid"] = self.uid
        d["images"] = list(self.images)
        d.pop("raw", None)
        return d
