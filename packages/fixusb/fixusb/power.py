"""Narrow mitigation. Only USB hubs, only power/control, never unbind a driver."""

import hashlib
import os
import re
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .diagnosis import PORT

DEVICES = Path("/sys/bus/usb/devices")


def read(directory, name):
    with os.fdopen(
        os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
    ) as stream:
        return stream.read().strip()


@contextmanager
def hub(port):
    if not re.fullmatch(PORT, port):
        raise ValueError("Expected a USB port path")
    directory = os.open(DEVICES / port, os.O_DIRECTORY | os.O_RDONLY)
    try:
        if (
            read(directory, "bDeviceClass") != "09"
            or read(directory, "authorized") != "1"
        ):
            raise ValueError("Only authorized USB hubs are eligible")
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        instance = [boot, port, str(os.fstat(directory).st_ino)]
        instance.extend(
            read(directory, field) for field in ("devnum", "idVendor", "idProduct")
        )
        token = hashlib.sha256(":".join(instance).encode()).hexdigest()[:24]
        yield directory, token
    finally:
        os.close(directory)


def plan(port):
    with hub(port) as (directory, token):
        if read(directory, "power/control") != "auto":
            raise ValueError("Hub is not in auto mode")
        return f"{port}@{token}"


def change(binding, *, restore=False):
    port, sep, expected = binding.partition("@")
    if not sep or not expected:
        raise ValueError("Expected port@instance from a live plan")
    before, after = ("on", "auto") if restore else ("auto", "on")
    with hub(port) as (directory, actual):
        if actual != expected or read(directory, "power/control") != before:
            raise ValueError("Device or power setting changed. Run a fresh probe")
        operation_id = uuid4().hex
        # Hold the original directory across the check and write. A hotplug
        # cannot redirect this descriptor to another device at the same path.
        fd = os.open(
            "power/control", os.O_WRONLY | os.O_NOFOLLOW | os.O_TRUNC, dir_fd=directory
        )
        with os.fdopen(fd, "w") as stream:
            stream.write(after + "\n")
        if read(directory, "power/control") != after:
            raise OSError("Unverified write. Inspect hub power/control before retrying")
    return {
        "operation_id": operation_id,
        "binding": binding,
        "before": before,
        "after": after,
        "verified": True,
    }
