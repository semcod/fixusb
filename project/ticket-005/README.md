# Ticket 005: Release FixUSB 0.2.0 with host health and optional systemd examples

- **ID**: ticket-005
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for continuing public FixUSB delivery through Goal. Release the merged read-only host health feature in 0.2.0. Align both version sources, include the two existing example units as inert distribution data and update installation instructions. Leave running services, USB settings and shared CI containers unchanged.

## Acceptance criteria

- [ ] AC-01: Verify synchronized metadata, all package tests and the release governance checks.
- [ ] AC-02: Build and check the wheel and source distribution, install both separately, verify the CLI and compare the example units to their sources. No unit activation.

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
| Estimated effort | 58 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
