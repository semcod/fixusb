"""Offline qualification for the Python environment intended to run FixUSB."""

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch


class CheckFailed(Exception):
    """An expected observer invariant did not hold."""


def require(condition, stage):
    if not condition:
        raise CheckFailed(stage)


def verify():
    from fixusb import cli, diagnosis, health, integrations, power
    from hostguard import tickets

    release = version("fixusb")
    route = "proc://uribus/eval/record"
    response = {
        "schema": "uritime.uribus/v1",
        "uri": route,
        "ok": True,
        "status": "succeeded",
        "result": {"recorded": True},
        "plan_event_id": "test-plan",
        "log_event_id": "test-log",
    }
    # Keep every device and transport synthetic. Only the ticket writer uses disk.
    with (
        tempfile.TemporaryDirectory(dir=Path.cwd()) as directory,
        patch.object(diagnosis, "journal") as journal,
        patch.object(health, "start"),
        patch.object(
            health,
            "finish",
            return_value={
                "status": "MEASURED",
                "unavailable": [],
                "physical_input": "UNVERIFIED",
            },
        ),
        patch.object(power, "change", side_effect=ValueError("unexpected write")),
        patch.object(integrations.socket, "gethostname", return_value="fixture"),
        patch.object(integrations.http.client, "HTTPConnection") as http,
    ):
        connection = http.return_value
        reply = connection.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps(response).encode()
        journal.return_value = ["[7.000] kernel: usb 4-5: SerialNumber: PRIVATE"]
        for fault in (False, True):
            if fault:
                journal.return_value.append(
                    "[8.000] kernel: xhci_hcd 0000:00:14.0: HC died"
                )
            http.reset_mock()
            with redirect_stdout(io.StringIO()) as output:
                code = cli.main(
                    [
                        "--host-health",
                        "--tickets-dir",
                        directory,
                        "--uribus-port",
                        "18799",
                    ]
                )
            report = json.loads(output.getvalue())
            require(
                code == 2 and report.get("journal_coverage") == "START_MISSING",
                "journal coverage",
            )
            require(
                report.get("plans") == []
                and report.get("tickets_written") == int(fault),
                "ticket delivery",
            )
            http.assert_called_once_with("127.0.0.1", 18799, timeout=3)
            require(connection.request.call_count == 1, "request count")
            method, path, body, headers = connection.request.call_args.args
            require((method, path) == ("POST", "/v1/uribus/call"), "bus route")
            require(headers["X-Urtlog-Principal"] == "service:fixusb", "bus identity")
            call = json.loads(body)
            args = call["arguments"]
            require(call["uri"] == route and not args["state_clean"], "bus state")
            expected = "FIXUSB_XHCI_DEAD" if fault else "FIXUSB_EVIDENCE_UNAVAILABLE"
            require(
                args["reason_code"] == expected and args["outcome"] == "failed",
                "bus reason",
            )
            require(
                "PRIVATE" not in body
                and report["uribus"]["log_event_id"] == "test-log",
                "bus receipt",
            )
        (path,) = Path(directory).glob("*.json")
        raw = path.read_text()
        item = json.loads(raw)
        require(
            item["schema"] == tickets.SCHEMA and item["signal"] == "XHCI_DEAD",
            "ticket schema",
        )
        require(
            item["proposedAction"] == "escalate" and item["killProposed"] is False,
            "ticket action",
        )
        require(
            "PRIVATE" not in raw
            and item["evidence"]["journal_coverage"] == "START_MISSING",
            "ticket evidence",
        )
    return {
        "fixusb": release,
        "ticket": "verified",
        "uribus": "simulated",
        "physical_input": "UNVERIFIED",
    }


if __name__ == "__main__":
    try:
        print(json.dumps(verify()))
    except CheckFailed as exc:
        sys.exit(
            f"Offline observer check failed at {exc}. Check FixUSB and HostGuard versions."
        )
    except ImportError as exc:
        sys.exit(f"Missing or incompatible observer dependency: {exc.name}")
    except (
        AssertionError,
        KeyError,
        TypeError,
        OSError,
        ValueError,
        AttributeError,
    ) as exc:
        sys.exit(
            f"Offline observer check failed ({type(exc).__name__}). Check FixUSB and HostGuard versions."
        )
