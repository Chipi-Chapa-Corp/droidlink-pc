# Droidlink PC

A small Python GTK app that opens a window with `Hello, World!`.

## Requirements

- Python 3
- GTK 4
- PyGObject

On Fedora-style systems, the system packages are usually:

```bash
sudo dnf install python3-gobject gtk4
```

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
make clean
```

Removes generated Python bytecode caches.
