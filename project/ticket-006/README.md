# Ticket 006: Block USB power changes and false clean reports when boot evidence is missing

- **ID**: ticket-006
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for continuing the requested FixUSB diagnostic and mitigation path through HostGuard and UriBus. Fix the observed false clean result and unsafe hub plan after journal rotation. Keep system services, hardware, controller state and production unchanged.

## Acceptance criteria

- [x] AC-01: Report unknown boot history and exit 2 when the live or previous journal lacks its kernel start marker.
- [x] AC-02: Keep observed USB faults in HostGuard and UriBus without claiming clean status or exposing device strings.
- [x] AC-03: Block plans, apply and restore on incomplete history. Verify complete boots and offline replay remain usable.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | L |
| Estimated effort | 63 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
