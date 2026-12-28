import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/fixusb"))
from fixusb import cli, diagnosis, integrations, power

FAIL = "[  100.200] kernel: usb 4-5.2: Failed to suspend device, error -71"
BOOT = "[    0.000000] kernel: Linux version 6.8.0"
DEAD = "[  101.100] kernel: xhci_hcd 0000:00:14.0: HC died; cleaning up"


def run(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


class Replay(unittest.TestCase):
    def test_controller_cascade(self):
        lines = [FAIL] * 3 + [
            DEAD.replace("HC died", "xHCI host not responding"),
            DEAD.replace("HC died", "xHCI host controller not responding"),
            DEAD,
            "[101.200] kernel: usb 3-9: SerialNumber: DO-NOT-SEND",
            "[101.300] kernel: usb 3-9: USB disconnect, device number 32",
            "[101.400] kernel: usb 3-3.2.1: USB disconnect, device number 12",
            "[104.400] kernel: usb 3-6: USB disconnect, device number 13",
        ]
        report = diagnosis.diagnose(lines)
        self.assertEqual(len(report["findings"]), 2)
        self.assertEqual(report["findings"][0]["disconnects_within_2s"], 2)
        self.assertEqual(report["eligible"], [])
        tickets = integrations.tickets(report)
        self.assertEqual(tickets[0]["severity"], "ERROR")
        self.assertFalse(tickets[0]["killProposed"])
        self.assertNotIn("DO-NOT-SEND", json.dumps(report))

    def test_replace_parent_resets_counters(self):
        for event in (
            "new SuperSpeed USB device",
            "reset high-speed USB device",
            "USB disconnect",
        ):
            report = diagnosis.diagnose([FAIL] * 3 + ["usb 4-5: " + event])
            self.assertFalse(report["eligible"])
            self.assertEqual(report["findings"][0]["count"], 3)

    def test_disconnects_alone_never_trigger_repair(self):
        report = diagnosis.diagnose(["usb 3-2: USB disconnect, device number 4"] * 4)
        self.assertEqual(report["findings"][0]["code"], "USB_REPEATED_DISCONNECT")
        self.assertEqual(report["eligible"], [])

    def test_old_evidence(self):
        self.assertFalse(diagnosis.diagnose([FAIL] * 4, now=4000)["findings"])
        self.assertEqual(diagnosis.diagnose([FAIL] * 2)["eligible"], [])

    def test_historical_boot_is_offline(self):
        with (
            patch.object(diagnosis, "journal", return_value=[BOOT] + [FAIL] * 4),
            patch.object(power, "plan") as plan,
        ):
            status, report = run("--previous")
            self.assertEqual(status, 1)
            self.assertEqual(report["plans"], [])
            plan.assert_not_called()

    def test_empty_journal_is_unknown(self):
        with patch("subprocess.run") as proc:
            proc.return_value.stdout = ""
            self.assertEqual(run()[0], 2)

    def test_truncated_journal_does_not_prove_a_clean_boot(self):
        message = "[300.0] kernel: usb 4-5: Product: Linux version fake"
        with patch("subprocess.run") as proc:
            proc.return_value.stdout = message
            for args in ([], ["--previous"]):
                status, report = run(*args)
                self.assertEqual(status, 2)
                self.assertEqual(report["usb_status"], "UNKNOWN")
                self.assertNotIn("disconnects", report)
                self.assertNotIn("fake", str(report))
            proc.return_value.stdout = BOOT + "\n" + message
            self.assertEqual(run()[0], 0)

    def test_bus_bucket(self):
        def event(count, now):
            return integrations.evaluation(diagnosis.diagnose([FAIL] * count), now=now)

        a = event(3, 10)
        self.assertEqual(a["idempotency_key"], event(4, 110)["idempotency_key"])
        self.assertNotEqual(a["idempotency_key"], event(3, 310)["idempotency_key"])
        self.assertEqual(a["arguments"]["progress_delta"], 0)
        self.assertEqual(a["arguments"]["failure_class"], "transient_infra")
        self.assertNotIn("grants", a)

    def test_bus_requires_ack(self):
        with patch("http.client.HTTPConnection") as factory:
            response = factory.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"ok":true}'
            with self.assertRaises(ValueError):
                integrations.emit({}, 1234)
            response.read.return_value = json.dumps(
                {
                    "schema": "uritime.uribus/v1",
                    "ok": True,
                    "uri": integrations.ROUTE,
                    "plan_event_id": "p",
                    "log_event_id": "l",
                    "status": "succeeded",
                    "result": {"recorded": True},
                }
            ).encode()
            self.assertEqual(integrations.emit({}, 1234)["log_event_id"], "l")
            factory.assert_called_with("127.0.0.1", 1234, timeout=3)


class Mitigation(unittest.TestCase):
    def setUp(self):
        # All writes confined to a disposable fake device tree.
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd())))
        self.enterContext(patch.object(power, "DEVICES", root))
        self.device = root / "4-5.2"
        (self.device / "power").mkdir(parents=True)
        for key, value in {
            "bDeviceClass": "09",
            "authorized": "1",
            "devnum": "2",
            "idVendor": "1234",
            "idProduct": "abcd",
            "power/control": "auto",
        }.items():
            (self.device / key).write_text(value + "\n")
        self.setting = self.device / "power/control"
        self.enterContext(patch.object(cli.time, "monotonic", return_value=105))
        self.lines = [BOOT] + [FAIL] * 3
        self.enterContext(patch.object(diagnosis, "journal", return_value=self.lines))

    def test_read_only_then_apply_and_restore(self):
        status, report = run()
        self.assertEqual(status, 1)
        (binding,) = report["plans"]
        self.assertEqual(self.setting.read_text(), "auto\n")
        code, result = run("--apply", binding)
        self.assertEqual(code, 0)
        self.assertTrue(result["change"]["verified"])
        self.assertEqual(self.setting.read_text(), "on\n")
        self.assertEqual(run("--apply", binding)[0], 2)
        self.assertEqual(run("--restore", binding)[0], 0)
        self.assertEqual(self.setting.read_text(), "auto\n")

    def test_rotation_invalidates_existing_plan_and_restore(self):
        binding = power.plan("4-5.2")
        self.lines.remove(BOOT)
        self.lines.append("[102.5] kernel: usb 3-9: USB disconnect")
        with patch.object(power, "change") as change:
            status, report = run()
            self.assertEqual(status, 2)
            self.assertEqual(report["plans"], [])
            self.assertEqual(report["observed_disconnects"], 1)
            self.assertEqual(report["tickets"][0]["signal"], "USB_SUSPEND_FAILED")
            with patch.object(integrations, "emit", return_value={}) as emit:
                self.assertEqual(run("--apply", binding, "--uribus-port", "1234")[0], 2)
                args = emit.call_args.args[0]["arguments"]
                self.assertEqual(args["progress_delta"], 0)
                self.assertEqual(args["outcome"], "failed")
            self.setting.write_text("on\n")
            self.assertEqual(run("--restore", binding)[0], 2)
            change.assert_not_called()

    def test_stale_instance(self):
        binding = power.plan("4-5.2")
        (self.device / "devnum").write_text("6")
        self.assertEqual(run("--apply", binding)[0], 2)
        self.assertEqual(self.setting.read_text(), "auto\n")

    def test_non_hub_and_invalid_path(self):
        (self.device / "bDeviceClass").write_text("03")
        for port in ("4-5.2", "../4-5.2", "usb4", "4-5.2:1.0"):
            with self.assertRaises(ValueError):
                power.plan(port)
        self.assertFalse(run()[1]["plans"])

    def test_controller_failure_blocks_write(self):
        binding = power.plan("4-5.2")
        self.lines.append(DEAD)
        self.assertEqual(run("--apply", binding)[0], 2)
        self.assertEqual(self.setting.read_text(), "auto\n")

    def test_delivery_failure_keeps_receipt(self):
        binding = power.plan("4-5.2")
        with patch.object(integrations, "emit", side_effect=OSError("offline")):
            code, report = run("--apply", binding, "--uribus-port", "1234")
        self.assertEqual(code, 2)
        self.assertTrue(report["change"]["verified"])
        self.assertEqual(self.setting.read_text(), "on\n")


class Integration(unittest.TestCase):
    def test_selected_port(self):
        with patch.object(diagnosis, "journal", return_value=[BOOT, DEAD]) as source:
            status, report = run("--previous")
            self.assertEqual(status, 1)
            source.assert_called_once_with(-1)
            self.assertEqual(
                report["tickets"][0]["schema"], "wellmanifest.hostguard/ticket/v1"
            )

    def test_real_hostguard_when_installed(self):
        try:
            from hostguard import tickets
        except ImportError:
            self.skipTest("Install HostGuard for its filesystem adapter")
        with (
            tempfile.TemporaryDirectory(dir=Path.cwd()) as temp,
            patch.object(diagnosis, "journal", return_value=[BOOT, DEAD]),
        ):
            for _ in range(2):
                status, report = run("--tickets-dir", temp)
                self.assertEqual(status, 1)
                self.assertEqual(report["tickets_written"], 1)
            (item,) = Path(temp).glob("*.json")
            self.assertEqual(json.loads(item.read_text())["schema"], tickets.SCHEMA)

    def test_replay_never_writes(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            trace = Path(temp) / "trace"
            trace.write_text(FAIL + "\n" + DEAD + "\n")
            with patch.object(power, "change") as change:
                self.assertEqual(run("--replay", str(trace))[0], 1)
                change.assert_not_called()

    def test_no_device_text_injection(self):
        self.assertFalse(
            diagnosis.diagnose(["[10.0] kernel: usb 4-2: Product: " + FAIL])["findings"]
        )


class Release(unittest.TestCase):
    def test_goal_commands_are_relative_to_the_nested_package(self):
        package = Path(__file__).resolve().parents[1] / "packages" / "fixusb"
        commands = (package / "goal.yaml").read_text().splitlines()
        build, upload = [
            line.strip()
            for line in commands
            if line.strip().startswith(("build:", "publish:"))
        ]
        self.assertEqual(build, "build: python3 -m build")
        self.assertEqual(
            upload, "publish: python3 -m twine upload dist/fixusb-{version}*"
        )
        self.assertTrue((package / "pyproject.toml").is_file())
