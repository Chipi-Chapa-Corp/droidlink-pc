# DroidLink PC

A small Python GTK app for discovering DroidLink phones on the LAN and opening a
WebSocket session to each connected phone.

## Requirements

- Python 3
- GTK 4
- PyGObject
- libsoup 3 GObject introspection bindings

On Fedora-style systems, the system packages are usually:

```bash
sudo dnf install python3-gobject gtk4 libsoup3
```

When the app starts it browses `_droidlink._tcp.local` directly with mDNS. When a
phone is discovered, DroidLink PC connects to `ws://address:port/`. TXT records
can override connection details with `path`, `ws_path`, `websocket_path`,
`scheme=wss`, `tls=true`, or `wss=true`.

## Commands

```bash
make venv
```

Creates `.venv` with `--system-site-packages` so the virtual environment can use the system GTK/PyGObject bindings. It then opens a new activated shell. Run `exit` to leave that shell.

```bash
make start
```

Creates `.venv` if needed, then starts the app.

```bash
make check
```

Runs a Python syntax check.

```bash
make smoke
```

Runs syntax checks plus the DroidLink smoke checks for mDNS parsing, discovery
socket startup, WebSocket sessions, and battery updates.

```bash
make test
```

Alias for `make smoke`.

```bash
make clean
```

Removes generated Python bytecode caches.
