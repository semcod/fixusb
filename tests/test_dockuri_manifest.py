from __future__ import annotations

import importlib
import json
import sys
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_ROOT / "src" / "dockuri.json"
PACKAGE_ROOT = REPO_ROOT / "packages" / "fixusb"
EXPECTED_SCHEMA = "wellmanifest.dockuri/manifest/v1"
EXPECTED_APP = "semcod-fixusb"
EXPECTED_VERSION = "1.0.0"
EXPECTED_REPOSITORY = "https://github.com/semcod/fixusb"
EXPECTED_AUTHORITY = "catalog_only_no_execution_grant"
ALLOWED_EFFECTS = frozenset({"pure", "read"})
EXPECTED_URI_PREFIX = "proc://semcod-fixusb/"


def _load_manifest() -> dict[str, Any]:
    raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        msg = "Manifest root must be a JSON object"
        raise TypeError(msg)
    return raw


def _resolve_runtime_ref(runtime_ref: str) -> Callable[..., Any]:
    pkg_root_str = str(PACKAGE_ROOT)
    if pkg_root_str not in sys.path:
        sys.path.insert(0, pkg_root_str)

    rel_path, symbol_name = runtime_ref.split(":", maxsplit=1)
    prefix = "packages/fixusb/"
    if not rel_path.startswith(prefix):
        msg = f"Unexpected runtime ref root: {runtime_ref}"
        raise ValueError(msg)
    module_path = rel_path[len(prefix) :]
    if module_path.endswith(".py"):
        module_path = module_path[:-3]
    module_name = module_path.replace("/", ".")
    module = importlib.import_module(module_name)
    target = getattr(module, symbol_name)
    if not callable(target):
        msg = f"Runtime ref is not callable: {runtime_ref}"
        raise TypeError(msg)
    return target  # type: ignore[no-any-return]


class TestDockuriManifest(unittest.TestCase):
    def test_dockuri_manifest_structure_and_closed_schemas(self) -> None:
        manifest = _load_manifest()

        self.assertEqual(manifest["schema"], EXPECTED_SCHEMA)
        self.assertEqual(manifest["app"], EXPECTED_APP)
        self.assertEqual(manifest["version"], EXPECTED_VERSION)
        self.assertEqual(manifest["repository"], EXPECTED_REPOSITORY)
        self.assertEqual(manifest["authority"], EXPECTED_AUTHORITY)
        self.assertIs(manifest["grants_execution_authority"], False)

        operations = manifest["operations"]
        self.assertIsInstance(operations, list)
        self.assertEqual(len(operations), 6)

        seen_ids: set[str] = set()
        seen_uris: set[str] = set()
        for op in operations:
            self.assertIsInstance(op, dict)
            op_id = op["id"]
            uri = op["uri"]
            description = op["description"]
            effects = op["effects"]
            runtime_ref = op["runtimeRef"]
            input_schema = op["inputSchema"]

            self.assertIsInstance(op_id, str)
            self.assertTrue(op_id)
            self.assertNotIn(op_id, seen_ids)
            seen_ids.add(op_id)

            self.assertIsInstance(uri, str)
            self.assertTrue(uri.startswith(EXPECTED_URI_PREFIX))
            self.assertTrue(uri.endswith("/v1"))
            self.assertNotIn(uri, seen_uris)
            seen_uris.add(uri)

            self.assertIsInstance(description, str)
            self.assertTrue(description)

            self.assertIsInstance(effects, list)
            self.assertTrue(effects)
            self.assertTrue(set(effects).issubset(ALLOWED_EFFECTS))

            self.assertIsInstance(runtime_ref, str)
            self.assertIn(":", runtime_ref)
            rel_path, symbol_name = runtime_ref.split(":", maxsplit=1)
            self.assertTrue((REPO_ROOT / rel_path).is_file())
            self.assertTrue(symbol_name)

            self.assertIsInstance(input_schema, dict)
            self.assertEqual(input_schema["type"], "object")
            self.assertIs(input_schema["additionalProperties"], False)
            self.assertIsInstance(input_schema["properties"], dict)

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        manifest = _load_manifest()
        by_id: dict[str, Callable[..., Any]] = {}
        for op in manifest["operations"]:
            by_id[op["id"]] = _resolve_runtime_ref(op["runtimeRef"])

        check_boot = by_id["check_fixusb_boot_marker"]
        self.assertTrue(check_boot(["[    0.000000] Linux version 6.17.0-generic"]))
        self.assertFalse(check_boot(["[   10.000000] usb 1-1: new device"]))

        diagnose = by_id["diagnose_fixusb_journal"]
        lines = [
            "[   10.000000] usb 1-1: Failed to suspend device, error -110",
            "[   11.000000] usb 1-1: Failed to suspend device, error -110",
            "[   12.000000] usb 1-1: Failed to suspend device, error -110",
        ]
        report = diagnose(lines, now=20.0)
        self.assertEqual(report["eligible"], ["1-1"])
        self.assertEqual(report["findings"][0]["code"], "USB_SUSPEND_FAILED")

        digest = by_id["compute_fixusb_digest"]
        d1 = digest({"k": 1})
        d2 = digest({"k": 1})
        self.assertEqual(d1, d2)
        self.assertEqual(len(d1), 24)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in d1))

        tickets = by_id["build_fixusb_hostguard_tickets"]
        projected = tickets(report)
        self.assertEqual(len(projected), 1)
        self.assertEqual(projected[0]["schema"], "wellmanifest.hostguard/ticket/v1")
        self.assertEqual(projected[0]["signal"], "USB_SUSPEND_FAILED")
        self.assertIs(projected[0]["killProposed"], False)

        evaluation = by_id["build_fixusb_uribus_evaluation"]
        envelope = evaluation(report, action="probe", now=1700000000)
        self.assertEqual(envelope["uri"], "proc://uribus/eval/record")
        self.assertTrue(envelope["idempotency_key"].startswith("fixusb:"))
        self.assertEqual(
            envelope["arguments"]["reason_code"], "FIXUSB_USB_SUSPEND_FAILED"
        )

        health_start = by_id["read_fixusb_health_start"]
        started_iso, monotonic_ts, counters = health_start()
        self.assertIsInstance(started_iso, str)
        self.assertIsInstance(monotonic_ts, float)
        self.assertIsInstance(counters, dict)
