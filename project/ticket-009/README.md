# Ticket 009: Detect incompatible UriBus retry keys in the installed HostGuard observer check

- **ID**: ticket-009
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for public FixUSB incident reporting with HostGuard and UriBus. Add installed observer qualification for repeated polls and changing summaries. Keep the environment offline and avoid activating any timer or hardware.

## Acceptance criteria

- [x] AC-01: Detect key reuse across changed summaries while allowing identical retries. Verify one stable HostGuard record. Reject 0.2.1 offline.
- [x] AC-02: Verify both installed package formats and validate independent recorded events on an isolated bus.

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
