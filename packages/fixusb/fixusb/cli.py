"""FixUSB command line."""

import argparse
import http.client
import json
import subprocess
import sys
import time
from pathlib import Path

from . import diagnosis, health, integrations, power


def parser():
    cli = argparse.ArgumentParser(
        description="Diagnose Linux USB failures and mitigate hub autosuspend"
    )
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--host-health",
        action="store_true",
        help="live read-only USB poll with one second or more of swap and PSI context",
    )
    mode.add_argument(
        "--previous", action="store_true", help="inspect previous boot, read only"
    )
    mode.add_argument(
        "--replay", type=Path, help="read one boot of kernel text, read only"
    )
    mode.add_argument(
        "--apply",
        metavar="PORT@INSTANCE",
        help="pin one eligible hub awake until unplugged",
    )
    mode.add_argument(
        "--restore", metavar="PORT@INSTANCE", help="restore auto on that same hub"
    )
    cli.add_argument(
        "--tickets-dir", type=Path, help="write tickets using installed HostGuard"
    )
    cli.add_argument(
        "--uribus-port", type=int, help="emit evaluation to local UriBus on this port"
    )
    return cli


def probe(options):
    if options.replay:
        with options.replay.open(errors="replace") as stream:
            report = diagnosis.diagnose(stream)
        report["source"] = "replay"
    else:
        lines = diagnosis.journal(-1 if options.previous else 0)
        report = diagnosis.diagnose(
            lines, now=None if options.previous else time.monotonic()
        )
        report["source"] = "previous" if options.previous else "current"
        if not diagnosis.has_boot_marker(lines):
            # Rotation can hide a controller outage earlier in this boot.
            # Keep positive observations without claiming complete counts.
            report["usb_status"] = "UNKNOWN"
            report["journal_coverage"] = "START_MISSING"
            report["error"] = "Kernel journal lacks the boot start marker"
            count = report.pop("disconnects")
            if count:
                report["observed_disconnects"] = count
            for finding in report["findings"]:
                finding["journal_coverage"] = report["journal_coverage"]
    candidates = report.pop("eligible")
    report["plans"] = []
    report["tickets"] = integrations.tickets(report)
    if report["source"] != "current" or options.host_health or report.get("error"):
        return report
    for port in candidates:
        try:
            report["plans"].append(power.plan(port))
        except (OSError, ValueError):
            continue
    return report


def main(argv=None):
    cli = parser()
    opts = cli.parse_args(argv)
    if (opts.previous or opts.replay) and (
        opts.tickets_dir or opts.uribus_port is not None
    ):
        cli.error("Historical samples cannot emit live events")
    if opts.uribus_port is not None and not 1 <= opts.uribus_port <= 65535:
        cli.error("Invalid UriBus port")
    report = {}
    try:
        if opts.host_health:
            sample = health.start()
            try:
                report = probe(opts)
            except (OSError, ValueError, subprocess.SubprocessError):
                report = {
                    "source": "current",
                    "usb_status": "UNKNOWN",
                    "error": "Live kernel evidence unavailable",
                }
            report["host_health"] = health.finish(sample, power.DEVICES)
            for ticket in report.get("tickets", []):
                ticket["evidence"] = {
                    **ticket["evidence"],
                    "host_health": report["host_health"],
                }
        else:
            report = probe(opts)
        controller_fault = any(
            finding["code"].startswith("XHCI") for finding in report.get("findings", [])
        )
        if opts.tickets_dir and "tickets" in report:
            try:
                from hostguard.tickets import write_tickets

                paths = write_tickets(report["tickets"], opts.tickets_dir)
                report["tickets_written"] = len(paths)
            except (OSError, ImportError, ValueError):
                if not opts.host_health and not controller_fault:
                    raise
                # A local ticket failure must not suppress the independent bus alert.
                report["tickets_error"] = "HostGuard delivery unavailable"
        action = "probe"
        if (opts.apply is not None or opts.restore is not None) and not report.get(
            "error"
        ):
            if controller_fault:
                # Refusing a write must not suppress the independent alarm.
                report["error"] = "Controller fault requires operator investigation"
            else:
                restoring = opts.restore is not None
                if not restoring and opts.apply not in report["plans"]:
                    raise ValueError("No matching live mitigation plan")
                report["change"] = power.change(
                    opts.restore if restoring else opts.apply, restore=restoring
                )
                report["plans"] = []
                action = "restore" if restoring else "mitigate"
        if opts.uribus_port is not None:
            report["uribus"] = integrations.emit(
                integrations.evaluation(report, action), opts.uribus_port
            )
    except (
        OSError,
        ValueError,
        ImportError,
        subprocess.SubprocessError,
        http.client.HTTPException,
    ) as exc:
        if "error" in report:
            report["delivery_error"] = str(exc)
        else:
            report["error"] = str(exc)
        print(json.dumps(report, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    if (
        report.get("error")
        or report.get("tickets_error")
        or (opts.host_health and report["host_health"]["unavailable"])
    ):
        return 2
    return 1 if report["findings"] and "change" not in report else 0


if __name__ == "__main__":
    sys.exit(main())
