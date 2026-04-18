from __future__ import annotations

from urllib.parse import quote


def normalise_service_type(service_type: str) -> str:
    service_type = service_type.strip().rstrip(".")
    if service_type.endswith(".local"):
        service_type = service_type[: -len(".local")]
    return service_type


def bool_txt(value: str | None) -> bool:
    return value is not None and value.lower() in {"1", "true", "yes", "wss", "tls"}


def websocket_path(txt: dict[str, str]) -> str:
    path = (
        txt.get("ws_path")
        or txt.get("websocket_path")
        or txt.get("path")
        or txt.get("ws")
        or "/"
    )

    if not path.startswith("/"):
        path = f"/{path}"

    return path


def websocket_url(address: str, port: int, txt: dict[str, str]) -> str:
    scheme = txt.get("scheme")
    if not scheme:
        scheme = "wss" if bool_txt(txt.get("tls")) or bool_txt(txt.get("wss")) else "ws"

    host = address
    if ":" in address and not address.startswith("["):
        host = f"[{address}]"

    return f"{scheme}://{host}:{port}{quote(websocket_path(txt), safe='/:?&=%')}"
