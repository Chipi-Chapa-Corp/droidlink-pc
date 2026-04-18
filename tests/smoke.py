#!/usr/bin/env python3

from __future__ import annotations

import socket
import struct
import sys
from pathlib import Path

import gi

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

gi.require_version("Soup", "3.0")
from gi.repository import GLib, Soup

from src.utils import (
    DNS_CLASS_IN,
    DNS_TYPE_A,
    DNS_TYPE_PTR,
    DNS_TYPE_SRV,
    DNS_TYPE_TXT,
    MdnsDiscovery,
    PhoneService,
    PhoneSession,
    dns_name,
    normalise_service_type,
    parse_battery_payload,
    service_fqdn,
    websocket_url,
)
from src.components import DroidlinkApplication
from src.main import main


def resource_record(name: str, record_type: int, rdata: bytes, ttl: int = 120) -> bytes:
    return dns_name(name) + struct.pack("!HHIH", record_type, DNS_CLASS_IN, ttl, len(rdata)) + rdata


def check_helpers():
    assert normalise_service_type("_droidlink._tcp.local.") == "_droidlink._tcp"
    assert parse_battery_payload('{"battery":{"level":42}}') == "42%"
    assert parse_battery_payload('{"type":"battery","percent":99,"charging":false}') == "99%"
    assert parse_battery_payload("battery=73 charging") == "73% charging"
    assert websocket_url("fe80::1", 7000, {"path": "ws", "tls": "true"}) == "wss://[fe80::1]:7000/ws"


def check_mdns_parser():
    instance = "Pixel 8._droidlink._tcp.local"
    host = "pixel.local"
    txt = b"".join(bytes([len(part)]) + part for part in [b"display_name=Pixel 8", b"id=pixel-8"])

    packet = struct.pack("!HHHHHH", 0, 0x8400, 0, 4, 0, 0)
    packet += resource_record(service_fqdn(), DNS_TYPE_PTR, dns_name(instance))
    packet += resource_record(instance, DNS_TYPE_SRV, struct.pack("!HHH", 0, 0, 8765) + dns_name(host))
    packet += resource_record(instance, DNS_TYPE_TXT, txt)
    packet += resource_record(host, DNS_TYPE_A, socket.inet_aton("192.168.1.23"))

    found = []
    discovery = MdnsDiscovery("_droidlink._tcp", found.append, lambda _key: None, print)
    discovery._handle_packet(packet)

    assert len(found) == 1
    phone = found[0]
    assert phone.name == "Pixel 8"
    assert phone.session_key == "pixel-8"
    assert phone.address == "192.168.1.23"
    assert phone.port == 8765


def check_mdns_socket():
    messages = []
    discovery = MdnsDiscovery("_droidlink._tcp", lambda _phone: None, lambda _key: None, messages.append)
    started = discovery.start()
    discovery.stop()

    assert started, "\n".join(messages) or "mDNS discovery did not start"


def check_websocket_session():
    loop = GLib.MainLoop()
    result = []
    server = Soup.Server()

    def on_ws(_server, _msg, _path, connection, _user_data):
        connection.send_text('{"battery":{"level":87,"charging":true}}')
        GLib.timeout_add(
            100,
            lambda: (connection.close(Soup.WebsocketCloseCode.NORMAL, "done"), False)[1],
        )

    server.add_websocket_handler("/", None, None, on_ws, None)
    server.listen_local(0, Soup.ServerListenOptions.IPV4_ONLY)
    port = server.get_listeners()[0].get_local_address().get_port()

    phone = PhoneService(
        key="local",
        session_key="local-phone",
        name="Local Phone",
        service_name="Local",
        service_type="_droidlink._tcp",
        domain="local",
        host="localhost",
        address="127.0.0.1",
        port=port,
    )

    def state_changed(_phone, state):
        result.append(("state", state))
        if state == "error":
            loop.quit()

    def battery(_phone, value):
        result.append(("battery", value))
        loop.quit()

    session = PhoneSession(phone, state_changed, battery)
    session.connect()
    GLib.timeout_add_seconds(3, lambda: (result.append(("timeout", None)), loop.quit(), False)[2])
    loop.run()

    assert ("battery", "87% charging") in result, result


def check_imports():
    assert main.__name__ == "main"
    assert DroidlinkApplication.__name__ == "DroidlinkApplication"


def main_smoke():
    checks = [
        ("helpers", check_helpers),
        ("mDNS parser", check_mdns_parser),
        ("mDNS socket", check_mdns_socket),
        ("WebSocket session", check_websocket_session),
        ("imports", check_imports),
    ]

    for label, check in checks:
        check()
        print(f"ok - {label}")


if __name__ == "__main__":
    main_smoke()
