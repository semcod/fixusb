# Ticket 004: Coordinate FixUSB package metadata and VERSION for one release PR

- **ID**: ticket-004
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION for continuing the FixUSB public release through Goal after ticket-003. The integration workstream owns VERSION but could not coordinate the nested Python version or its published README in the same release. Add those two exact metadata paths. Keep product code and tests outside this release scope. No publication credentials, activation, merge rights or CI policy changes.

## Acceptance criteria

- [ ] AC-01: Check the release request for VERSION, packages/fixusb/pyproject.toml and packages/fixusb/README.md together.
- [ ] AC-02: Confirm integration still rejects packages/fixusb/fixusb/cli.py and all other coordination settings are identical.
- [ ] AC-03: Run application tests, governance and wellman before submitting the change for independent review.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | M |
| Estimated effort | 60 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
