# Ticket 008: Keep USB change receipts distinct and deliver controller alarms on refused repairs

- **ID**: ticket-008
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for continuing the requested FixUSB incident detection and guarded recovery over HostGuard and UriBus. Correct the reproduced HTTP 409, duplicate power receipts and missing escalation on a refused controller operation. No live hardware, service, CI or production changes.

## Acceptance criteria

- [x] AC-01: Keep identical polls stable and separate changed bus payloads.
- [x] AC-02: Distinguish each verified change and keep the same key on retry, without exposing device bindings.
- [x] AC-03: Forward the observed controller fault when power changes are refused. Prove with a disposable device tree and an isolated UriBus server.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 56/100 |
| Complexity | M |
| Estimated effort | 60 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
