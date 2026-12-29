from __future__ import annotations

import importlib
import json
import re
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


def _assert_schema_closed(schema: Any, path: str) -> None:
    if not isinstance(schema, dict) or not schema:
        msg = f"{path}: schema must be a non-empty object"
        raise AssertionError(msg)
    if "anyOf" in schema:
        branches = schema["anyOf"]
        if not isinstance(branches, list) or not branches:
            msg = f"{path}: anyOf must be a non-empty array"
            raise AssertionError(msg)
        for idx, branch in enumerate(branches):
            _assert_schema_closed(branch, f"{path}.anyOf[{idx}]")
        return
    if "const" in schema:
        return
    schema_type = schema.get("type")
    if schema_type == "object":
        if schema.get("additionalProperties") is not False:
            msg = f"{path}: object schema must set additionalProperties=false"
            raise AssertionError(msg)
        props = schema.get("properties")
        if not isinstance(props, dict):
            msg = f"{path}: object schema must declare properties dict"
            raise AssertionError(msg)
        for prop_name, prop_schema in props.items():
            _assert_schema_closed(prop_schema, f"{path}.properties.{prop_name}")
        return
    if schema_type == "array":
        if "items" not in schema:
            msg = f"{path}: array schema must declare closed items"
            raise AssertionError(msg)
        _assert_schema_closed(schema["items"], f"{path}.items")
        if "prefixItems" in schema:
            prefix_items = schema["prefixItems"]
            if not isinstance(prefix_items, list) or not prefix_items:
                msg = f"{path}: prefixItems must be a non-empty list"
                raise AssertionError(msg)
            for idx, item_schema in enumerate(prefix_items):
                _assert_schema_closed(item_schema, f"{path}.prefixItems[{idx}]")
        return
    if schema_type in {"boolean", "string", "integer", "number", "null"}:
        return
    msg = f"{path}: unsupported or open schema {schema!r}"
    raise AssertionError(msg)


def _validate_value(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema:
        expected = schema["const"]
        if type(value) is not type(expected) or value != expected:
            msg = f"{path}: expected const {expected!r}, got {value!r}"
            raise AssertionError(msg)
        return
    if "anyOf" in schema:
        for branch in schema["anyOf"]:
            try:
                _validate_value(value, branch, path)
            except AssertionError:
                continue
            else:
                return
        msg = f"{path}: value {value!r} matched no anyOf branch"
        raise AssertionError(msg)

    schema_type = schema.get("type")
    if schema_type == "boolean":
        if not isinstance(value, bool):
            raise AssertionError(f"{path}: expected boolean, got {type(value).__name__}")
        return
    if schema_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise AssertionError(f"{path}: expected integer, got {type(value).__name__}")
        if "minimum" in schema and value < schema["minimum"]:
            raise AssertionError(f"{path}: integer {value} < minimum {schema['minimum']}")
        if "enum" in schema and value not in schema["enum"]:
            raise AssertionError(f"{path}: integer {value} not in enum {schema['enum']}")
        return
    if schema_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AssertionError(f"{path}: expected number, got {type(value).__name__}")
        return
    if schema_type == "string":
        if not isinstance(value, str):
            raise AssertionError(f"{path}: expected string, got {type(value).__name__}")
        if "minLength" in schema and len(value) < schema["minLength"]:
            raise AssertionError(f"{path}: string length {len(value)} < {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise AssertionError(f"{path}: string {value!r} does not match {schema['pattern']!r}")
        if "enum" in schema and value not in schema["enum"]:
            raise AssertionError(f"{path}: string {value!r} not in enum {schema['enum']}")
        return
    if schema_type == "object":
        if not isinstance(value, dict):
            raise AssertionError(f"{path}: expected object, got {type(value).__name__}")
        props = schema["properties"]
        for req in schema.get("required", ()):
            if req not in value:
                raise AssertionError(f"{path}: missing required key {req!r}")
        if schema.get("additionalProperties") is False:
            extras = set(value.keys()) - set(props.keys())
            if extras:
                raise AssertionError(f"{path}: unexpected properties {sorted(extras)}")
        for key, item in value.items():
            if key in props:
                _validate_value(item, props[key], f"{path}.{key}")
        return
    if schema_type == "array":
        if not isinstance(value, list):
            raise AssertionError(f"{path}: expected array, got {type(value).__name__}")
        if "minItems" in schema and len(value) < schema["minItems"]:
            raise AssertionError(f"{path}: array length {len(value)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise AssertionError(f"{path}: array length {len(value)} > maxItems {schema['maxItems']}")
        prefix_items = schema.get("prefixItems", ())
        for idx, item in enumerate(value):
            if idx < len(prefix_items):
                _validate_value(item, prefix_items[idx], f"{path}[{idx}]")
            else:
                _validate_value(item, schema["items"], f"{path}[{idx}]")
        return
    raise AssertionError(f"{path}: unsupported schema {schema!r}")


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

            output_schema = op["outputSchema"]
            _assert_schema_closed(output_schema, f"{op_id}.outputSchema")

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        manifest = _load_manifest()
        by_id: dict[str, Callable[..., Any]] = {}
        schemas_by_id: dict[str, dict[str, Any]] = {}
        for op in manifest["operations"]:
            by_id[op["id"]] = _resolve_runtime_ref(op["runtimeRef"])
            schemas_by_id[op["id"]] = op["outputSchema"]

        check_boot = by_id["check_fixusb_boot_marker"]
        boot_ok = check_boot(["[    0.000000] Linux version 6.17.0-generic"])
        self.assertTrue(boot_ok)
        self.assertFalse(check_boot(["[   10.000000] usb 1-1: new device"]))
        _validate_value(boot_ok, schemas_by_id["check_fixusb_boot_marker"])

        diagnose = by_id["diagnose_fixusb_journal"]
        lines = [
            "[   10.000000] usb 1-1: Failed to suspend device, error -110",
            "[   11.000000] usb 1-1: Failed to suspend device, error -110",
            "[   12.000000] usb 1-1: Failed to suspend device, error -110",
        ]
        report = diagnose(lines, now=20.0)
        self.assertEqual(report["eligible"], ["1-1"])
        self.assertEqual(report["findings"][0]["code"], "USB_SUSPEND_FAILED")
        _validate_value(report, schemas_by_id["diagnose_fixusb_journal"])

        digest = by_id["compute_fixusb_digest"]
        d1 = digest({"k": 1})
        d2 = digest({"k": 1})
        self.assertEqual(d1, d2)
        self.assertEqual(len(d1), 24)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in d1))
        _validate_value(d1, schemas_by_id["compute_fixusb_digest"])

        tickets = by_id["build_fixusb_hostguard_tickets"]
        projected = tickets(report)
        self.assertEqual(len(projected), 1)
        self.assertEqual(projected[0]["schema"], "wellmanifest.hostguard/ticket/v1")
        self.assertEqual(projected[0]["signal"], "USB_SUSPEND_FAILED")
        self.assertIs(projected[0]["killProposed"], False)
        _validate_value(projected, schemas_by_id["build_fixusb_hostguard_tickets"])

        evaluation = by_id["build_fixusb_uribus_evaluation"]
        envelope = evaluation(report, action="probe", now=1700000000)
        self.assertEqual(envelope["uri"], "proc://uribus/eval/record")
        self.assertTrue(envelope["idempotency_key"].startswith("fixusb:"))
        self.assertEqual(
            envelope["arguments"]["reason_code"], "FIXUSB_USB_SUSPEND_FAILED"
        )
        _validate_value(envelope, schemas_by_id["build_fixusb_uribus_evaluation"])

        health_start = by_id["read_fixusb_health_start"]
        started_iso, monotonic_ts, counters = health_start()
        self.assertIsInstance(started_iso, str)
        self.assertIsInstance(monotonic_ts, float)
        self.assertIsInstance(counters, dict)
        _validate_value(
            [started_iso, monotonic_ts, counters],
            schemas_by_id["read_fixusb_health_start"],
        )

    def test_output_schema_rejects_invalid_shapes(self) -> None:
        manifest = _load_manifest()
        schemas_by_id = {op["id"]: op["outputSchema"] for op in manifest["operations"]}

        with self.assertRaises(AssertionError):
            _validate_value("true", schemas_by_id["check_fixusb_boot_marker"])
        with self.assertRaises(AssertionError):
            _validate_value("not-hex", schemas_by_id["compute_fixusb_digest"])
        with self.assertRaises(AssertionError):
            _validate_value(
                {
                    "findings": [{"code": "UNKNOWN_CODE", "target": "1-1", "count": 1}],
                    "disconnects": 0,
                    "affected_ports": [],
                    "eligible": [],
                },
                schemas_by_id["diagnose_fixusb_journal"],
            )
        with self.assertRaises(AssertionError):
            _validate_value(
                {
                    "findings": [],
                    "disconnects": 0,
                    "affected_ports": [],
                    "eligible": [],
                    "extra": True,
                },
                schemas_by_id["diagnose_fixusb_journal"],
            )
        with self.assertRaises(AssertionError):
            _validate_value(
                ["2026-12-29T22:00:00+00:00", 1.5],
                schemas_by_id["read_fixusb_health_start"],
            )
        with self.assertRaises(AssertionError):
            _validate_value(
                ["2026-12-29T22:00:00+00:00", 1.5, {"unexpected": 1}],
                schemas_by_id["read_fixusb_health_start"],
            )
