#!/usr/bin/env python3

import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk


class HelloWorldApplication(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="dev.kitkat.DroidlinkPc",
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )

    def do_activate(self):
        window = self.props.active_window

        if window is None:
            window = Gtk.ApplicationWindow(application=self)
            window.set_title("Droidlink PC")
            window.set_default_size(360, 200)

            header_bar = Gtk.HeaderBar()
            header_bar.set_show_title_buttons(True)
            header_bar.set_decoration_layout(":close")
            window.set_titlebar(header_bar)

            label = Gtk.Label(label="Hello, World!")
            label.set_margin_top(24)
            label.set_margin_bottom(24)
            label.set_margin_start(24)
            label.set_margin_end(24)
            window.set_child(label)

        window.present()


def main():
    app = HelloWorldApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
