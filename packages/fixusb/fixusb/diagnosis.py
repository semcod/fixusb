"""One boot per sample. No USB serial numbers or raw journal messages leave this module."""

import re
import subprocess
from collections import Counter

PORT = r"[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*"
DEVICE = re.compile(rf"\busb ({PORT}): (.+)")
SUSPEND = re.compile(r"Failed to suspend device, error (-[0-9]+)")
CONTROLLER = re.compile(
    r"\bxhci_hcd ([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]): "
    r"(HC died|xHCI host controller not responding|xHCI host not responding)"
)
THRESHOLD = 3
STAMP = re.compile(r"^\[\s*([0-9]+\.[0-9]+)\]")
WINDOW = 3600


def journal(boot):
    result = subprocess.run(
        [
            "/usr/bin/journalctl",
            "--no-pager",
            "--quiet",
            "-k",
            "-b",
            str(boot),
            "-o",
            "short-monotonic",
            "--no-hostname",
            "--grep",
            r"^(Linux version |usb [0-9]+-|xhci_hcd )",
        ],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        check=True,
    )
    lines = result.stdout.splitlines()
    if not any(STAMP.match(line) for line in lines):
        raise ValueError("No readable kernel evidence for the selected boot")
    return lines


def has_boot_marker(lines):
    # journalctl selects the kernel banner in addition to USB and xHCI lines.
    # An embedded device string must never satisfy this check.
    return any(
        re.match(r"^\[\s*[0-9]+\.[0-9]+\]\s+(?:kernel: )?Linux version \S", line)
        for line in lines
    )


def diagnose(lines, *, now=None):
    controllers = {}
    errors = Counter()
    current = Counter()
    disconnects = Counter()
    disconnect_events = []
    died_at = {}
    for line in lines:
        stamp = STAMP.match(line)
        if stamp:
            # Suppress embedded USB-like text in device strings.
            line = line[stamp.end() :].lstrip().removeprefix("kernel: ")
            if not line.startswith(("usb ", "xhci_hcd ")):
                continue
            if line.startswith("usb ") and not DEVICE.match(line):
                continue
        at = float(stamp[1]) if stamp else None
        if match := (CONTROLLER.match(line) if stamp else CONTROLLER.search(line)):
            address, message = match.groups()
            if message.startswith("xHCI host not"):
                controllers.setdefault(address, "XHCI_TIMEOUT")
            else:
                controllers[address] = "XHCI_DEAD"
                if at is not None:
                    died_at.setdefault(address, at)
        if not (match := DEVICE.search(line)):
            continue
        port, message = match.groups()
        if message.startswith("USB disconnect") and at is not None:
            disconnect_events.append((at, port))
        if now is not None and (at is None or not 0 <= now - at <= WINDOW):
            continue
        if failure := SUSPEND.match(message):
            errors[port, failure[1]] += 1
            current[port] += 1
        elif message.startswith(("USB disconnect", "new ", "reset ")):
            if message.startswith("USB disconnect"):
                disconnects[port] += 1
            # A replacement at the same port never inherits repair eligibility.
            for child in list(current):
                if child == port or child.startswith(port + "."):
                    del current[child]

    findings = [
        {"code": code, "target": address, "count": 1}
        for address, code in sorted(controllers.items())
    ]
    for incident in findings:
        start = died_at.get(incident["target"])
        if start is not None:
            incident["disconnects_within_2s"] = sum(
                0 <= at - start <= 2 for at, _ in disconnect_events
            )
    for (port, errno), count in sorted(errors.items()):
        findings.append(
            {
                "code": "USB_SUSPEND_FAILED",
                "target": port,
                "count": count,
                "errno": int(errno),
            }
        )
    for port, count in sorted(disconnects.items()):
        if count >= THRESHOLD:
            findings.append(
                {"code": "USB_REPEATED_DISCONNECT", "target": port, "count": count}
            )
    eligible = (
        [] if controllers else sorted(p for p, n in current.items() if n >= THRESHOLD)
    )
    return {
        "findings": findings,
        "disconnects": sum(disconnects.values()),
        "affected_ports": sorted(disconnects),
        "eligible": eligible,
    }
