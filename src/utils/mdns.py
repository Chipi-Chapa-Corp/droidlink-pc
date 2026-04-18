from __future__ import annotations

import socket
import struct
import time
from typing import Callable

import gi

from .constants import (
    DNS_CLASS_IN,
    DNS_TYPE_A,
    DNS_TYPE_AAAA,
    DNS_TYPE_PTR,
    DNS_TYPE_SRV,
    DNS_TYPE_TXT,
    LOCAL_DOMAIN,
    MDNS_GROUP,
    MDNS_PORT,
    SERVICE_TYPE,
)
from .models import PhoneService
from .websocket import normalise_service_type

gi.require_version("GLib", "2.0")
from gi.repository import GLib


class MdnsPacket:
    def __init__(self, data: bytes):
        self.data = data

    def read_u16(self, offset: int) -> tuple[int, int]:
        return struct.unpack_from("!H", self.data, offset)[0], offset + 2

    def read_u32(self, offset: int) -> tuple[int, int]:
        return struct.unpack_from("!I", self.data, offset)[0], offset + 4

    def read_name(self, offset: int) -> tuple[str, int]:
        labels = []
        cursor = offset
        jumped = False
        next_offset = offset
        seen_offsets = set()

        while True:
            if cursor >= len(self.data):
                raise ValueError("DNS name is outside the packet")

            length = self.data[cursor]
            if length == 0:
                cursor += 1
                if not jumped:
                    next_offset = cursor
                break

            if length & 0xC0 == 0xC0:
                if cursor + 1 >= len(self.data):
                    raise ValueError("DNS compression pointer is outside the packet")
                pointer = ((length & 0x3F) << 8) | self.data[cursor + 1]
                if pointer in seen_offsets:
                    raise ValueError("DNS compression loop")
                seen_offsets.add(pointer)
                if not jumped:
                    next_offset = cursor + 2
                cursor = pointer
                jumped = True
                continue

            cursor += 1
            label = self.data[cursor : cursor + length]
            labels.append(label.decode("utf-8", errors="replace"))
            cursor += length
            if not jumped:
                next_offset = cursor

        return ".".join(labels), next_offset

    def parse_records(self) -> list[dict]:
        if len(self.data) < 12:
            return []

        qdcount, ancount, nscount, arcount = struct.unpack_from("!HHHH", self.data, 4)
        offset = 12

        for _index in range(qdcount):
            _name, offset = self.read_name(offset)
            offset += 4

        records = []
        for _index in range(ancount + nscount + arcount):
            name, offset = self.read_name(offset)
            record_type, offset = self.read_u16(offset)
            record_class, offset = self.read_u16(offset)
            ttl, offset = self.read_u32(offset)
            rdlength, offset = self.read_u16(offset)
            rdata_offset = offset
            offset += rdlength

            if offset > len(self.data):
                break

            records.append(
                {
                    "name": name.rstrip("."),
                    "type": record_type,
                    "class": record_class & 0x7FFF,
                    "ttl": ttl,
                    "rdata": self.data[rdata_offset:offset],
                    "rdata_offset": rdata_offset,
                }
            )

        return records

    def read_rdata_name(self, record: dict) -> str:
        name, _offset = self.read_name(record["rdata_offset"])
        return name.rstrip(".")


def dns_name(name: str) -> bytes:
    encoded = bytearray()
    for label in name.strip(".").split("."):
        label_bytes = label.encode("utf-8")
        if len(label_bytes) > 63:
            raise ValueError(f"DNS label is too long: {label}")
        encoded.append(len(label_bytes))
        encoded.extend(label_bytes)
    encoded.append(0)
    return bytes(encoded)


def mdns_query(questions: list[tuple[str, int]]) -> bytes:
    packet = bytearray(struct.pack("!HHHHHH", 0, 0, len(questions), 0, 0, 0))
    for name, record_type in questions:
        packet.extend(dns_name(name))
        packet.extend(struct.pack("!HH", record_type, DNS_CLASS_IN))
    return bytes(packet)


def decode_txt_rdata(rdata: bytes) -> dict[str, str]:
    values: dict[str, str] = {}
    offset = 0

    while offset < len(rdata):
        length = rdata[offset]
        offset += 1
        if length == 0:
            continue

        text = rdata[offset : offset + length].decode("utf-8", errors="replace")
        offset += length
        if "=" in text:
            key, value = text.split("=", 1)
            values[key.strip().lower()] = value.strip()
        elif text:
            values[text.strip().lower()] = "true"

    return values


def instance_display_name(instance_name: str) -> str:
    suffix = f".{normalise_service_type(SERVICE_TYPE)}.{LOCAL_DOMAIN}"
    if instance_name.lower().endswith(suffix.lower()):
        return instance_name[: -len(suffix)]
    return instance_name.split(".", 1)[0]


def service_fqdn() -> str:
    return f"{normalise_service_type(SERVICE_TYPE)}.{LOCAL_DOMAIN}"


class MdnsDiscovery:
    """Browse DroidLink DNS-SD advertisements directly over mDNS."""

    def __init__(
        self,
        service_type: str,
        on_found: Callable[[PhoneService], None],
        on_removed: Callable[[str], None],
        on_error: Callable[[str], None],
    ):
        self.service_type = normalise_service_type(service_type)
        self.on_found = on_found
        self.on_removed = on_removed
        self.on_error = on_error
        self.socket: socket.socket | None = None
        self.channel: GLib.IOChannel | None = None
        self.watch_id: int | None = None
        self.query_timer_id: int | None = None
        self.expire_timer_id: int | None = None
        self.services: dict[str, dict] = {}
        self.host_addresses: dict[str, set[str]] = {}

    def start(self) -> bool:
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
            self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
            self.socket.bind(("", MDNS_PORT))
            membership = socket.inet_aton(MDNS_GROUP) + socket.inet_aton("0.0.0.0")
            self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
            self.socket.setblocking(False)

            self.channel = GLib.IOChannel.unix_new(self.socket.fileno())
            self.watch_id = GLib.io_add_watch(
                self.channel,
                GLib.IO_IN | GLib.IO_ERR | GLib.IO_HUP,
                self._read_ready,
            )
            self.query_timer_id = GLib.timeout_add_seconds(8, self._send_browse_query)
            self.expire_timer_id = GLib.timeout_add_seconds(3, self._expire_services)
            self._send_browse_query()
            return True
        except Exception as exc:
            self.stop()
            self.on_error(f"Could not start DroidLink LAN discovery: {exc}")
            return False

    def stop(self):
        if self.watch_id is not None:
            GLib.source_remove(self.watch_id)
            self.watch_id = None

        if self.query_timer_id is not None:
            GLib.source_remove(self.query_timer_id)
            self.query_timer_id = None

        if self.expire_timer_id is not None:
            GLib.source_remove(self.expire_timer_id)
            self.expire_timer_id = None

        if self.socket is not None:
            try:
                self.socket.close()
            except OSError:
                pass

        self.socket = None
        self.channel = None

    def _send_browse_query(self):
        self._send_questions([(service_fqdn(), DNS_TYPE_PTR)])
        return GLib.SOURCE_CONTINUE

    def _send_questions(self, questions: list[tuple[str, int]]):
        if self.socket is None:
            return

        try:
            self.socket.sendto(mdns_query(questions), (MDNS_GROUP, MDNS_PORT))
        except OSError as exc:
            self.on_error(f"Could not send DroidLink discovery query: {exc}")

    def _read_ready(self, _channel, condition):
        if condition & (GLib.IO_ERR | GLib.IO_HUP):
            self.on_error("DroidLink discovery socket closed.")
            return GLib.SOURCE_REMOVE

        if self.socket is None:
            return GLib.SOURCE_REMOVE

        while True:
            try:
                data, _address = self.socket.recvfrom(9000)
            except BlockingIOError:
                break
            except OSError as exc:
                self.on_error(f"Could not read DroidLink discovery response: {exc}")
                return GLib.SOURCE_CONTINUE

            try:
                self._handle_packet(data)
            except ValueError:
                continue

        return GLib.SOURCE_CONTINUE

    def _handle_packet(self, data: bytes):
        packet = MdnsPacket(data)
        records = packet.parse_records()
        changed_services = set()

        for record in records:
            if record["class"] != DNS_CLASS_IN:
                continue

            name = record["name"]
            record_type = record["type"]
            ttl = max(int(record["ttl"]), 1)

            if record_type == DNS_TYPE_PTR and name == service_fqdn():
                instance_name = packet.read_rdata_name(record)
                service = self._service(instance_name)
                service["expires_at"] = time.monotonic() + ttl
                changed_services.add(instance_name)
                self._send_questions(
                    [
                        (instance_name, DNS_TYPE_SRV),
                        (instance_name, DNS_TYPE_TXT),
                    ]
                )

            elif record_type == DNS_TYPE_SRV and name in self.services:
                rdata = record["rdata"]
                if len(rdata) < 7:
                    continue
                _priority, _weight, port = struct.unpack_from("!HHH", rdata, 0)
                target = packet.read_rdata_name(
                    {
                        "rdata_offset": record["rdata_offset"] + 6,
                    }
                )
                service = self._service(name)
                service["port"] = int(port)
                service["host"] = target
                service["expires_at"] = time.monotonic() + ttl
                changed_services.add(name)
                self._send_questions(
                    [
                        (target, DNS_TYPE_A),
                        (target, DNS_TYPE_AAAA),
                    ]
                )

            elif record_type == DNS_TYPE_TXT and name in self.services:
                service = self._service(name)
                service["txt"] = decode_txt_rdata(record["rdata"])
                service["expires_at"] = time.monotonic() + ttl
                changed_services.add(name)

            elif record_type == DNS_TYPE_A and len(record["rdata"]) == 4:
                self.host_addresses.setdefault(name, set()).add(
                    socket.inet_ntop(socket.AF_INET, record["rdata"])
                )
                changed_services.update(self._services_for_host(name))

            elif record_type == DNS_TYPE_AAAA and len(record["rdata"]) == 16:
                self.host_addresses.setdefault(name, set()).add(
                    socket.inet_ntop(socket.AF_INET6, record["rdata"])
                )
                changed_services.update(self._services_for_host(name))

        for instance_name in changed_services:
            self._publish_service(instance_name)

    def _service(self, instance_name: str) -> dict:
        return self.services.setdefault(
            instance_name,
            {
                "name": instance_name,
                "host": None,
                "port": None,
                "txt": {},
                "expires_at": time.monotonic() + 30,
            },
        )

    def _services_for_host(self, host: str) -> set[str]:
        return {
            instance_name
            for instance_name, service in self.services.items()
            if service.get("host") == host
        }

    def _publish_service(self, instance_name: str):
        service = self.services.get(instance_name)
        if not service or not service.get("host") or not service.get("port"):
            return

        addresses = sorted(self.host_addresses.get(service["host"], set()), key=address_sort_key)
        if not addresses:
            return

        txt = service.get("txt", {})
        key = instance_name
        device_id = (
            txt.get("id")
            or txt.get("device_id")
            or txt.get("android_id")
            or txt.get("phone_id")
            or key
        )
        display_name = (
            txt.get("display_name")
            or txt.get("device")
            or txt.get("model")
            or txt.get("name")
            or instance_display_name(instance_name)
        )

        self.on_found(
            PhoneService(
                key=key,
                session_key=str(device_id),
                name=str(display_name),
                service_name=instance_name,
                service_type=self.service_type,
                domain=LOCAL_DOMAIN,
                host=str(service["host"]),
                address=addresses[0],
                port=int(service["port"]),
                txt=txt,
            )
        )

    def _expire_services(self):
        now = time.monotonic()
        for instance_name, service in list(self.services.items()):
            if service["expires_at"] <= now:
                self.services.pop(instance_name, None)
                self.on_removed(instance_name)
        return GLib.SOURCE_CONTINUE


def address_sort_key(address: str) -> tuple[int, str]:
    return (1 if ":" in address else 0, address)
