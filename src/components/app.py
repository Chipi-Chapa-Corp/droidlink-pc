from __future__ import annotations

import gi

from .phone_row import PhoneRow
from ..utils import (
    LOCAL_DOMAIN,
    SERVICE_TYPE,
    MdnsDiscovery,
    PhoneService,
    PhoneSession,
    normalise_service_type,
)

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk


class DroidlinkApplication(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="dev.kitkat.DroidlinkPc",
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.discovery: MdnsDiscovery | None = None
        self.phones_by_service: dict[str, PhoneService] = {}
        self.service_to_session: dict[str, str] = {}
        self.rows: dict[str, PhoneRow] = {}
        self.phones_by_session: dict[str, PhoneService] = {}
        self.sessions: dict[str, PhoneSession] = {}
        self.session_states: dict[str, str] = {}
        self.batteries: dict[str, str] = {}
        self.list_box: Gtk.ListBox | None = None
        self.empty_label: Gtk.Label | None = None
        self.status_label: Gtk.Label | None = None

    def do_activate(self):
        window = self.props.active_window

        if window is None:
            window = Gtk.ApplicationWindow(application=self)
            window.set_title("DroidLink PC")
            window.set_default_size(520, 360)

            header_bar = Gtk.HeaderBar()
            header_bar.set_show_title_buttons(True)
            header_bar.set_decoration_layout(":close")

            refresh_button = Gtk.Button(label="Refresh")
            refresh_button.connect("clicked", self._refresh_clicked)
            header_bar.pack_start(refresh_button)
            window.set_titlebar(header_bar)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            root.set_margin_top(18)
            root.set_margin_bottom(18)
            root.set_margin_start(18)
            root.set_margin_end(18)

            title = Gtk.Label(label="Phones on this network", xalign=0)
            title.add_css_class("title-2")
            root.append(title)

            self.status_label = Gtk.Label(xalign=0)
            self.status_label.add_css_class("dim-label")
            root.append(self.status_label)

            self.empty_label = Gtk.Label(
                label="Looking for phones advertising DroidLink.",
                xalign=0,
            )
            self.empty_label.set_margin_top(24)
            self.empty_label.set_margin_bottom(24)
            self.empty_label.add_css_class("dim-label")
            root.append(self.empty_label)

            self.list_box = Gtk.ListBox()
            self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
            self.list_box.add_css_class("boxed-list")
            root.append(self.list_box)

            window.set_child(root)
            self._start_discovery()

        window.present()

    def do_shutdown(self):
        for session in list(self.sessions.values()):
            session.disconnect()

        if self.discovery:
            self.discovery.stop()

        super().do_shutdown()

    def _refresh_clicked(self, _button):
        self._start_discovery()

    def _start_discovery(self):
        if self.discovery:
            self.discovery.stop()

        for phone in list(self.phones_by_service.values()):
            phone.advertised = False
            if phone.session_key in self.sessions:
                self._update_row(phone.session_key)
            else:
                self._remove_row(phone.session_key)

        self.discovery = MdnsDiscovery(
            SERVICE_TYPE,
            self._phone_found,
            self._phone_removed,
            self._discovery_error,
        )
        if self.discovery.start():
            self._set_status(
                f"Browsing {normalise_service_type(SERVICE_TYPE)}.{LOCAL_DOMAIN} on the LAN."
            )
        self._update_empty_state()

    def _phone_found(self, phone: PhoneService):
        self.phones_by_service[phone.key] = phone
        self.service_to_session[phone.key] = phone.session_key
        self.phones_by_session[phone.session_key] = phone

        row = self.rows.get(phone.session_key)
        if row is None:
            row = PhoneRow(phone, self._toggle_connection)
            self.rows[phone.session_key] = row
            if self.list_box is not None:
                self.list_box.append(row)
        else:
            row.update_phone(phone)

        self._update_row(phone.session_key)
        self._update_empty_state()

    def _phone_removed(self, key: str):
        session_key = self.service_to_session.get(key)
        phone = self.phones_by_service.get(key)
        if not session_key or not phone:
            return

        phone.advertised = False
        if self.phones_by_session.get(session_key, phone).key == key:
            self.phones_by_session[session_key] = phone

        if session_key not in self.sessions:
            self._remove_row(session_key)
        else:
            self._update_row(session_key)

        self._update_empty_state()

    def _discovery_error(self, message: str):
        self._set_status(message)

    def _toggle_connection(self, phone: PhoneService):
        session_key = phone.session_key
        session = self.sessions.get(session_key)

        if session and session.state == "connected":
            session.disconnect()
            self.sessions.pop(session_key, None)
            self.session_states[session_key] = "disconnected"
            self.batteries.pop(session_key, None)
            if phone.advertised:
                self._update_row(session_key)
            else:
                self._remove_row(session_key)
                self._update_empty_state()
            return

        if session and session.state == "connecting":
            return

        self.batteries.pop(session_key, None)
        session = PhoneSession(phone, self._session_state_changed, self._battery_reported)
        self.sessions[session_key] = session
        self.session_states[session_key] = "connecting"
        self._update_row(session_key)
        session.connect()

    def _session_state_changed(self, phone: PhoneService, state: str):
        self.session_states[phone.session_key] = state
        if state in {"disconnected", "error"}:
            self.sessions.pop(phone.session_key, None)

        if state == "disconnected" and not phone.advertised:
            self._remove_row(phone.session_key)
            self._update_empty_state()
            return

        self._update_row(phone.session_key)

    def _battery_reported(self, phone: PhoneService, battery: str):
        self.batteries[phone.session_key] = battery
        self._update_row(phone.session_key)

    def _update_row(self, session_key: str):
        row = self.rows.get(session_key)
        if row is None:
            return

        phone = self._phone_for_session(session_key)
        if phone:
            row.update_phone(phone)

        row.update_session(
            self.session_states.get(session_key, "disconnected"),
            self.batteries.get(session_key),
        )

    def _remove_row(self, session_key: str):
        row = self.rows.pop(session_key, None)
        if row is not None and self.list_box is not None:
            self.list_box.remove(row)

        for key, mapped_session_key in list(self.service_to_session.items()):
            if mapped_session_key == session_key:
                self.service_to_session.pop(key, None)
                self.phones_by_service.pop(key, None)

        self.session_states.pop(session_key, None)
        self.batteries.pop(session_key, None)
        self.phones_by_session.pop(session_key, None)

    def _phone_for_session(self, session_key: str) -> PhoneService | None:
        return self.phones_by_session.get(session_key)

    def _update_empty_state(self):
        if self.empty_label is None:
            return

        has_rows = bool(self.rows)
        self.empty_label.set_visible(not has_rows)
        if self.list_box is not None:
            self.list_box.set_visible(has_rows)

    def _set_status(self, message: str):
        if self.status_label is not None:
            self.status_label.set_label(message)
