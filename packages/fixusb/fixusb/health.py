"""Read-only Linux context for a live USB poll. Never infer input recovery."""

import time
from datetime import UTC, datetime
from pathlib import Path

PROC = Path("/proc")


def _lines(path):
    try:
        return path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError):
        return []


def _fields(path, names, unit=None):
    result = {}
    for line in _lines(path):
        match line.split():
            case [key, value, *units] if key in names and value.isdecimal():
                if units == ([unit] if unit else []):
                    result[key] = int(value)
    return result


def _counters():
    result = _fields(PROC / "vmstat", {"pswpin", "pswpout"})
    for resource in ("memory", "io"):
        for line in _lines(PROC / "pressure" / resource):
            match line.split():
                case ["some" | "full" as kind, *fields]:
                    for field in fields:
                        key, _, value = field.partition("=")
                        if key == "total" and value.isdecimal():
                            result[f"{resource}_{kind}"] = int(value)
    return result


def _hid_interfaces(devices):
    # USB interface class 03 includes non-keyboard devices. Never read input.
    try:
        entries = list(devices.iterdir())
        if not any(p.name.startswith("usb") for p in entries):
            return None
        return sum(
            int((p / "bInterfaceClass").read_text().strip(), 16) == 3
            for p in entries
            if ":" in p.name
        )
    except (OSError, ValueError):
        return None


def start():
    return datetime.now(UTC).isoformat(), time.monotonic(), _counters()


def finish(sample, devices):
    started, before, first = sample
    remaining = 1.0 - (time.monotonic() - before)
    if remaining > 0:
        time.sleep(remaining)
    last = _counters()
    elapsed = time.monotonic() - before

    def delta(key):
        if (
            key not in first
            or key not in last
            or last[key] < first[key]
            or elapsed <= 0
        ):
            return None
        return last[key] - first[key]

    mem = _fields(PROC / "meminfo", {"MemAvailable:", "SwapFree:", "SwapTotal:"}, "kB")
    used = None
    if (
        "SwapFree:" in mem
        and "SwapTotal:" in mem
        and mem["SwapFree:"] <= mem["SwapTotal:"]
    ):
        used = mem["SwapTotal:"] - mem["SwapFree:"]
    measurements = {
        "available_kib": mem.get("MemAvailable:"),
        "swap_used_kib": used,
        "swap_total_kib": mem.get("SwapTotal:"),
        "usb_hid_interfaces": _hid_interfaces(devices),
    }
    for key in ("pswpin", "pswpout"):
        measurements[key + "_pages"] = delta(key)
    for key in ("memory_some", "memory_full", "io_some", "io_full"):
        stalled_us = delta(key)
        measurements[key + "_pct"] = (
            round(stalled_us / (elapsed * 10_000), 4)
            if stalled_us is not None
            else None
        )
    missing = [k for k, v in measurements.items() if v is None]
    return {
        "started_utc": started,
        "window_seconds": round(elapsed, 6),
        "status": "UNKNOWN" if missing else "MEASURED",
        "unavailable": missing,
        "physical_input": "UNVERIFIED",
        **measurements,
    }
