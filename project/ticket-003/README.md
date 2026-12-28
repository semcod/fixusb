# Ticket 003: Correlate USB incidents with host pressure in opt-in HostGuard observations

- **ID**: ticket-003
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for the requested continuation of Atlas r6.26 H01/H02 in FixUSB. Provide read-only, time-bounded Linux pressure context for the existing HostGuard and UriBus integrations. Keep activation separate. Exclude hardware writes, memory tuning, reset and deployment.

## Acceptance criteria

- [ ] AC-01: Verify USB and memory/IO evidence in the same live poll and mark incomplete samples unknown.
- [ ] AC-02: Keep alerts available if one sink fails and prevent live measurements on replay or repair.
- [ ] AC-03: Verify opt-in user timer examples, run tests and check the current boot without writes.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
