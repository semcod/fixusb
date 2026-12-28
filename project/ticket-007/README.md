# Ticket 007: Verify installed FixUSB and HostGuard incident delivery offline before scheduling

- **ID**: ticket-007
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for the requested public FixUSB integration. Verify installed components together under synthetic journal rotation before scheduling. Align package instructions with the corrected behavior. No live service or hardware changes.

## Acceptance criteria

- [x] AC-01: Exercise the installed observer, HostGuard ticket writer and UriBus request and acknowledgement handling offline. Fail when the adapter is missing or the producer reports a false clean.
- [x] AC-02: Align the package and instructions with the tested patch and validate both distributions.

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
| Estimated effort | 57 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
