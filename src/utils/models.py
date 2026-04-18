from __future__ import annotations

from dataclasses import dataclass, field

from .websocket import websocket_url


@dataclass
class PhoneService:
    key: str
    session_key: str
    name: str
    service_name: str
    service_type: str
    domain: str
    host: str
    address: str
    port: int
    txt: dict[str, str] = field(default_factory=dict)
    advertised: bool = True

    @property
    def endpoint(self) -> str:
        return f"{self.address}:{self.port}"

    @property
    def url(self) -> str:
        return websocket_url(self.address, self.port, self.txt)
