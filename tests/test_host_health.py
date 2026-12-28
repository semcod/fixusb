"""Offline poll tests with synthetic Linux counters and USB interfaces."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/fixusb"))
from fixusb import cli, diagnosis, health, integrations, power

BOOT = "[    0.000000] kernel: Linux version 6.8.0"
DEAD = "[101.100] kernel: xhci_hcd 0000:00:14.0: HC died; cleaning up"
FAIL = "[100.100] kernel: usb 4-5.2: Failed to suspend device, error -71"


class Health(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.devices = self.root / "devices"
        (self.devices / "usb1").mkdir(parents=True)
        for interface, klass in (("1-2:1.0", "03"), ("1-2:1.1", "ff")):
            path = self.devices / interface
            path.mkdir()
            (path / "bInterfaceClass").write_text(klass)
        (self.root / "pressure").mkdir()
        (self.root / "meminfo").write_text(
            "MemAvailable: 8192 kB\nSwapFree: 0 kB\nSwapTotal: 1024 kB\n"
        )
        self.counters(100, 2, 0)
        self.enterContext(patch.object(health, "PROC", self.root))
        self.enterContext(patch.object(power, "DEVICES", self.devices))
        self.enterContext(patch("time.monotonic", return_value=102.0))
        self.enterContext(patch("time.sleep"))
        self.journal = self.enterContext(
            patch.object(diagnosis, "journal", return_value=[BOOT])
        )
        self.emit = self.enterContext(
            patch.object(integrations, "emit", return_value={"ack": True})
        )

    def counters(self, pages_in, pages_out, total):
        (self.root / "vmstat").write_text(f"pswpin {pages_in}\npswpout {pages_out}\n")
        for resource in ("io", "memory"):
            (self.root / "pressure" / resource).write_text(
                f"some avg10=0.01 total={total}\nfull total={total // 2}\n"
            )

    def poll(self, *args):
        with (
            patch("time.monotonic", side_effect=[100.0, 101.0, 101.5, 102.0]),
            redirect_stdout(io.StringIO()) as out,
        ):
            result = cli.main(["--host-health", *args])
        return result, json.loads(out.getvalue())

    def test_active_swap_and_psi_do_not_create_usb_faults(self):
        def simulate(boot):
            self.counters(120, 42, 500000)
            return [BOOT]

        self.journal.side_effect = simulate
        status, report = self.poll()
        self.assertEqual(status, 0)
        self.assertEqual(report["tickets"], [])
        values = report["host_health"]
        self.assertEqual(values["memory_some_pct"], 25)
        self.assertEqual(values["io_full_pct"], 12.5)
        self.assertEqual(values["window_seconds"], 2)
        self.assertEqual(values["pswpin_pages"], 20)
        self.assertEqual(values["pswpout_pages"], 40)
        self.assertEqual(values["available_kib"], 8192)
        self.assertEqual(values["swap_used_kib"], 1024)
        self.assertEqual(values["usb_hid_interfaces"], 1)
        self.assertEqual(values["physical_input"], "UNVERIFIED")

    def test_counter_reset_and_missing_sources_are_unknown(self):
        sample = health.start()
        self.counters(2, 2, 10)
        (self.root / "pressure/io").unlink()
        (self.root / "meminfo").write_text("MemAvailable: broken kB\n")
        with patch("time.monotonic", return_value=103.0):
            values = health.finish(sample, self.root / "absent")
        self.assertEqual(values["status"], "UNKNOWN")
        self.assertEqual(values["pswpout_pages"], 0)
        for key in (
            "available_kib",
            "swap_used_kib",
            "pswpin_pages",
            "io_full_pct",
            "usb_hid_interfaces",
        ):
            self.assertIsNone(values[key])
            self.assertIn(key, values["unavailable"])

    def test_suspend_warning_never_generates_a_health_mode_repair(self):
        self.journal.return_value = [BOOT] + [FAIL] * 3
        with patch.object(power, "plan") as plan:
            status, report = self.poll()
        plan.assert_not_called()
        self.assertEqual(status, 1)
        self.assertEqual(report["plans"], [])
        self.assertEqual(report["tickets"][0]["proposedAction"], "warn")

    def test_incomplete_measurement_cannot_claim_success(self):
        (self.root / "pressure/memory").unlink()
        status, _ = self.poll("--uribus-port", "1234")
        self.assertEqual(status, 2)
        event = self.emit.call_args.args[0]["arguments"]
        self.assertEqual(event["reason_code"], "FIXUSB_EVIDENCE_UNAVAILABLE")
        self.assertFalse(event["state_clean"])

    def test_rotation_retains_faults_and_distinguishes_bus_events(self):
        def sample(lines):
            self.journal.return_value = lines
            status, report = self.poll("--uribus-port", "1234")
            return status, report, self.emit.call_args.args[0]

        with patch("time.time", return_value=600):
            _, _, clean = sample([BOOT])
            status, _, partial = sample(["[100.100] kernel: usb 4-5.2: new USB device"])
            self.assertEqual(status, 2)
            self.assertFalse(partial["arguments"]["state_clean"])
            self.assertEqual(
                partial["arguments"]["reason_code"], "FIXUSB_EVIDENCE_UNAVAILABLE"
            )
            self.assertNotEqual(clean["idempotency_key"], partial["idempotency_key"])
            _, _, full = sample([BOOT, DEAD])
            status, report, alert = sample([DEAD])
            self.assertEqual(status, 2)
            self.assertEqual(report["host_health"]["status"], "MEASURED")
            ticket = report["tickets"][0]
            self.assertEqual(ticket["proposedAction"], "escalate")
            self.assertEqual(ticket["evidence"]["journal_coverage"], "START_MISSING")
            self.assertNotEqual(full["idempotency_key"], alert["idempotency_key"])
            self.assertNotEqual(partial["idempotency_key"], alert["idempotency_key"])
            self.assertEqual(alert["arguments"]["reason_code"], "FIXUSB_XHCI_DEAD")
            self.assertIn("usb=UNKNOWN", alert["arguments"]["detail"])
            self.assertFalse(alert["arguments"]["state_clean"])

    def test_missing_journal_retains_pressure_and_warns_bus(self):
        self.journal.side_effect = PermissionError("private data")
        status, report = self.poll("--uribus-port", "1234")
        self.assertEqual(status, 2)
        self.assertEqual(report["usb_status"], "UNKNOWN")
        self.assertNotIn("disconnects", report)
        self.assertEqual(report["host_health"]["status"], "MEASURED")
        event = self.emit.call_args.args[0]["arguments"]
        self.assertIn("usb=UNKNOWN", event["detail"])
        self.assertNotIn("private data", str(event))
        self.assertFalse(event["state_clean"])

    def test_fault_survives_partial_context_and_ticket_failure(self):
        self.journal.return_value = [BOOT] + [FAIL] * 3 + [DEAD]
        (self.root / "pressure/io").unlink()
        with (
            patch.dict(sys.modules, {"hostguard.tickets": None}),
            patch.object(power, "change") as change,
        ):
            status, report = self.poll(
                "--tickets-dir", str(self.root), "--uribus-port", "1234"
            )
        change.assert_not_called()
        self.assertEqual(status, 2)
        self.assertIn("tickets_error", report)
        self.assertEqual(report["plans"], [])
        event = self.emit.call_args.args[0]["arguments"]
        self.assertEqual(event["reason_code"], "FIXUSB_XHCI_DEAD")
        self.assertNotIn("available_kib", event["detail"])
        self.assertNotIn("0000:00", event["detail"])

    def test_live_ticket_context_keeps_stable_identity(self):
        try:
            from hostguard import tickets
        except ImportError:
            self.skipTest("Install HostGuard for its filesystem adapter")
        self.journal.return_value = [BOOT, DEAD]
        directory = self.root / "tickets"
        for _ in range(2):
            status, report = self.poll("--tickets-dir", str(directory))
            self.assertEqual(status, 1)
            self.assertEqual(report["tickets_written"], 1)
        (path,) = directory.glob("*.json")
        item = json.loads(path.read_text())
        self.assertEqual(item["schema"], tickets.SCHEMA)
        self.assertEqual(item["proposedAction"], "escalate")
        self.assertFalse(item["killProposed"])
        self.assertEqual(item["evidence"]["host_health"], report["host_health"])

    def test_incompatible_modes_and_unmodified_default(self):
        for args in (
            ["--previous"],
            ["--replay", "trace"],
            ["--apply", "x"],
            ["--restore", "x"],
        ):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main(["--host-health", *args])
        with patch.object(health, "start") as start, redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main([]), 0)
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
