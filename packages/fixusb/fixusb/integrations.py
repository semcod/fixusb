"""HostGuard ticket projection and loopback-only UriBus delivery."""

import hashlib
import http.client
import json
import socket
import time

ROUTE = "proc://uribus/eval/record"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]


def tickets(report):
    result = []
    for finding in report["findings"]:
        code = finding["code"]
        target = "usb:" + finding["target"]
        critical = code.startswith("XHCI")
        result.append(
            {
                "schema": "wellmanifest.hostguard/ticket/v1",
                "id": "hg-ticket-" + digest([code, target, finding.get("errno")]),
                "kind": "host.threat",
                "title": f"{code} {target}",
                "severity": "ERROR" if critical else "WARNING",
                "signal": code,
                "subjectRef": target,
                "classification": "usb_fault",
                "proposedAction": "escalate" if critical else "warn",
                "killProposed": False,
                "evidence": finding,
            }
        )
    return result


def evaluation(report, action="probe", *, now=None):
    unknown = report.get("usb_status") == "UNKNOWN"
    findings = report.get("findings", []) if unknown else report["findings"]
    failed = bool(findings) and action == "probe"
    reason = "FIXUSB_" + (findings[0]["code"] if failed else action.upper() + "_OK")
    health = report.get("host_health")
    incomplete = unknown or bool(health and health["unavailable"])
    if incomplete and not failed:
        reason = "FIXUSB_EVIDENCE_UNAVAILABLE"
        failed = True
    host = socket.gethostname()
    bucket = int(time.time() if now is None else now) // 300
    # Ticket IDs distinguish ports without exposing the device in the summary.
    subjects = (
        sorted(t["id"] for t in tickets(report)) if "findings" in report else None
    )
    args = {
        "target_urn": "urn:fixusb:host:" + host,
        "executor": "service:fixusb",
        "outcome": "failed" if failed else "succeeded",
        "failure_class": "transient_infra" if failed else "none",
        "progress_delta": 0 if action == "probe" else 1,
        "state_clean": not findings and not incomplete,
        "reason_code": reason,
        "detail": "usb=UNKNOWN"
        if unknown
        else f"findings={len(findings)} disconnects={report['disconnects']}",
    }
    if health:
        args["detail"] += f" evidence={health['status']} physical_input=UNVERIFIED"
    # A key must never refer to different wire arguments. Coalesce identical
    # polls, but retain each verified write's identity across retry windows.
    change = report.get("change")
    window = None if change else bucket
    key = digest(
        [window, action, subjects, report.get("journal_coverage"), change, args]
    )
    args["subject_event_id"] = "fixusb-" + key
    return {
        "uri": ROUTE,
        "tenant": "default",
        "arguments": args,
        "idempotency_key": "fixusb:" + key,
    }


def emit(call, port):
    # No proxies, redirects, supplied credentials or bus-provided commands.
    if not 1 <= port <= 65535:
        raise ValueError("Invalid UriBus port")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request(
            "POST",
            "/v1/uribus/call",
            json.dumps(call),
            {
                "Content-Type": "application/json",
                "X-Urtlog-Principal": "service:fixusb",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OSError(f"UriBus HTTP {response.status}")
        body = json.loads(response.read(65536))
        if (
            not isinstance(body, dict)
            or body.get("schema") != "uritime.uribus/v1"
            or body.get("ok") is not True
            or body.get("uri") != ROUTE
            or body.get("status") != "succeeded"
            or not isinstance(body.get("result"), dict)
            or body["result"].get("recorded") is not True
            or not body.get("plan_event_id")
            or not body.get("log_event_id")
        ):
            raise ValueError("Missing or invalid UriBus confirmation")
        return {k: body[k] for k in ("plan_event_id", "log_event_id")}
    finally:
        conn.close()
