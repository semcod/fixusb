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

        def poll(lines, status, reason, count):
            journal.return_value = lines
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
            if status == 2:
                require(
                    report.get("journal_coverage") == "START_MISSING",
                    "journal coverage",
                )
            require(code == status and report.get("plans") == [], "read-only poll")
            require(report.get("tickets_written") == count, "ticket delivery")
            http.assert_called_once_with("127.0.0.1", 18799, timeout=3)
            require(connection.request.call_count == 1, "request count")
            method, path, body, headers = connection.request.call_args.args
            require((method, path) == ("POST", "/v1/uribus/call"), "bus route")
            require(headers["X-Urtlog-Principal"] == "service:fixusb", "bus identity")
            call = json.loads(body)
            args = call["arguments"]
            require(call["uri"] == route and args["state_clean"] is False, "bus state")
            require(
                args["reason_code"] == reason and args["outcome"] == "failed",
                "bus reason",
            )
            require(
                "PRIVATE" not in body
                and report["uribus"]["log_event_id"] == "test-log",
                "bus receipt",
            )
            return call

        partial = ["[7.000] kernel: usb 4-5: SerialNumber: PRIVATE"]
        alarm = "FIXUSB_XHCI_DEAD"
        poll(partial, 2, "FIXUSB_EVIDENCE_UNAVAILABLE", 0)
        partial.append("[8.000] kernel: xhci_hcd 0000:00:14.0: HC died")
        poll(partial, 2, alarm, 1)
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

        # A late disconnect changes the summary of the same controller outage.
        # Keep the ticket, but never send different arguments with the same key.
        complete = ["[0.000] kernel: Linux version 6.8.0", *partial]
        with (
            patch.object(integrations.time, "time", return_value=600),
            patch.object(cli.time, "monotonic", return_value=10),
        ):
            first = poll(complete, 1, alarm, 1)
            require(poll(complete, 1, alarm, 1) == first, "stable retry")
            complete.append("[8.500] kernel: usb 4-5: USB disconnect")
            changed = poll(complete, 1, alarm, 1)
        require("disconnects=1" in changed["arguments"]["detail"], "disconnect count")
        require(
            first["idempotency_key"] != changed["idempotency_key"],
            "changed summary key",
        )
        require(
            first["arguments"]["subject_event_id"]
            != changed["arguments"]["subject_event_id"],
            "changed subject event",
        )
        require(list(Path(directory).glob("*.json")) == [path], "ticket identity")
        require(
            json.loads(path.read_text())["evidence"]["disconnects_within_2s"] == 1,
            "ticket refresh",
        )
    return {
        "fixusb": release,
        "ticket": "verified",
        "uribus": "simulated",
        "retry_keys": "verified",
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
