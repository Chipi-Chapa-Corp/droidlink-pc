from __future__ import annotations

import json
import re


def parse_battery_payload(payload: str) -> str | None:
    payload = payload.strip()
    if not payload:
        return None

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return parse_plain_battery_payload(payload)

    if not isinstance(data, dict):
        return None

    candidates = [data]
    for key in ("battery", "battery_state", "status"):
        value = data.get(key)
        if isinstance(value, dict):
            candidates.append(value)

    for candidate in candidates:
        level = first_present(
            candidate,
            "level",
            "percent",
            "percentage",
            "battery",
            "battery_level",
        )
        if level is None:
            continue

        charging = first_present(candidate, "charging", "is_charging", "plugged")
        state = first_present(candidate, "state", "status")
        battery = format_battery(level, charging, state)
        if battery:
            return battery

    return None


def parse_plain_battery_payload(payload: str) -> str | None:
    match = re.search(r"battery(?:_level)?\s*[:=]\s*(\d{1,3})", payload, re.I)
    if not match:
        match = re.search(r"\b(\d{1,3})\s*%", payload)

    if not match:
        return None

    return format_battery(match.group(1), "charging" in payload.lower(), None)


def first_present(values: dict, *keys: str):
    for key in keys:
        if key in values and values[key] is not None:
            return values[key]
    return None


def format_battery(level, charging, state) -> str | None:
    try:
        percent = int(round(float(level)))
    except (TypeError, ValueError):
        return None

    percent = max(0, min(100, percent))
    suffix = ""

    if isinstance(charging, bool):
        suffix = " charging" if charging else ""
    elif charging is not None and str(charging).lower() in {"1", "true", "yes", "charging"}:
        suffix = " charging"
    elif state is not None and "charg" in str(state).lower():
        suffix = " charging"

    return f"{percent}%{suffix}"
