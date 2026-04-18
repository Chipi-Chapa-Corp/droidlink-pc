from __future__ import annotations

from typing import Callable

import gi

from .battery import parse_battery_payload
from .models import PhoneService

gi.require_version("Soup", "3.0")
from gi.repository import Gio, GLib, Soup


class PhoneSession:
    def __init__(
        self,
        phone: PhoneService,
        on_state_changed: Callable[[PhoneService, str], None],
        on_battery: Callable[[PhoneService, str], None],
    ):
        self.phone = phone
        self.on_state_changed = on_state_changed
        self.on_battery = on_battery
        self.soup_session = Soup.Session()
        self.cancellable = Gio.Cancellable()
        self.connection: Soup.WebsocketConnection | None = None
        self.state = "connecting"
        self.error: str | None = None

    def connect(self):
        message = Soup.Message.new("GET", self.phone.url)
        if message is None:
            self._set_error("Invalid WebSocket URL")
            return

        self._set_state("connecting")
        self.soup_session.websocket_connect_async(
            message,
            None,
            None,
            GLib.PRIORITY_DEFAULT,
            self.cancellable,
            self._connected,
            None,
        )

    def disconnect(self):
        self.cancellable.cancel()
        if self.connection is not None:
            try:
                self.connection.close(Soup.WebsocketCloseCode.NORMAL, "Disconnect")
            except Exception:
                pass

        self.connection = None
        self._set_state("disconnected")

    def _connected(self, session: Soup.Session, result, _user_data):
        try:
            self.connection = session.websocket_connect_finish(result)
        except GLib.Error as exc:
            if not self.cancellable.is_cancelled():
                self._set_error(exc.message)
            return

        self.connection.connect("closed", self._closed)
        self.connection.connect("error", self._websocket_error)
        self.connection.connect("message", self._message)
        self._set_state("connected")

    def _closed(self, _connection):
        self.connection = None
        if self.state != "disconnected":
            self._set_state("disconnected")

    def _websocket_error(self, _connection, error):
        self._set_error(str(error))

    def _message(self, _connection, message_type, message):
        if message_type != Soup.WebsocketDataType.TEXT:
            return

        payload = bytes(message.get_data()).decode("utf-8", errors="replace")
        battery = parse_battery_payload(payload)
        if battery:
            self.on_battery(self.phone, battery)

    def _set_state(self, state: str):
        self.state = state
        self.on_state_changed(self.phone, state)

    def _set_error(self, message: str):
        self.error = message
        self.state = "error"
        self.on_state_changed(self.phone, "error")
