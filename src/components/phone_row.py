from __future__ import annotations

from typing import Callable

import gi

from ..utils import PhoneService

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class PhoneRow(Gtk.ListBoxRow):
    def __init__(self, phone: PhoneService, on_toggle: Callable[[PhoneService], None]):
        super().__init__()
        self.phone = phone
        self.on_toggle = on_toggle

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        text_box.set_hexpand(True)

        self.name_label = Gtk.Label(xalign=0)
        self.name_label.add_css_class("heading")

        self.detail_label = Gtk.Label(xalign=0)
        self.detail_label.add_css_class("dim-label")

        self.battery_label = Gtk.Label(xalign=0)
        self.battery_label.add_css_class("dim-label")

        text_box.append(self.name_label)
        text_box.append(self.detail_label)
        text_box.append(self.battery_label)

        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        controls.set_valign(Gtk.Align.CENTER)

        self.status_label = Gtk.Label()
        self.status_label.add_css_class("dim-label")

        self.button = Gtk.Button()
        self.button.set_size_request(104, -1)
        self.button.connect("clicked", self._toggle_clicked)

        controls.append(self.status_label)
        controls.append(self.button)

        root.append(text_box)
        root.append(controls)
        self.set_child(root)

        self.update_phone(phone)
        self.update_session("disconnected", None)

    def update_phone(self, phone: PhoneService):
        self.phone = phone
        self.name_label.set_label(phone.name)
        discovery_state = "Advertised" if phone.advertised else "Not advertised"
        self.detail_label.set_label(f"{discovery_state} at {phone.endpoint}")

    def update_session(self, state: str, battery: str | None):
        if state == "connected":
            self.status_label.set_label("Connected")
            self.button.set_label("Disconnect")
            self.button.set_sensitive(True)
            self.battery_label.set_label(f"Battery: {battery or 'waiting for report'}")
        elif state == "connecting":
            self.status_label.set_label("Connecting")
            self.button.set_label("Connecting")
            self.button.set_sensitive(False)
            self.battery_label.set_label(f"Battery: {battery or '--'}")
        elif state == "error":
            self.status_label.set_label("Connection failed")
            self.button.set_label("Retry")
            self.button.set_sensitive(self.phone.advertised)
            self.battery_label.set_label(f"Battery: {battery or '--'}")
        else:
            self.status_label.set_label("Available" if self.phone.advertised else "Offline")
            self.button.set_label("Connect")
            self.button.set_sensitive(self.phone.advertised)
            self.battery_label.set_label("Battery: --")

    def _toggle_clicked(self, _button):
        self.on_toggle(self.phone)
