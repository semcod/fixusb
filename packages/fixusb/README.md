# FixUSB

Diagnose Linux USB failures and keep one affected hub awake when autosuspend repeatedly fails. FixUSB never resets a controller, unbinds a driver, flashes firmware or injects input.

## Install and inspect

Use Python 3.11 or newer. Live monitoring requires access to the systemd kernel journal and Linux sysfs. Install from PyPI in a virtual environment and check the current boot.

```sh
python3 -m pip install 'fixusb==0.2.2'
fixusb --host-health
```

For a source installation, run the following from the repository root.

```sh
python3 -m pip install ./packages/fixusb
fixusb
fixusb --previous
fixusb --replay kernel.txt
```

The default command inspects the current boot. Device warnings cover the last hour. xHCI failures remain visible for that boot. The previous boot and single-boot text replay are offline diagnostics. Use `journalctl -k -b -1 -o short-monotonic --no-hostname` for timestamped input. A controller failure includes the number of USB disconnects seen within two seconds across the host. Timing alone cannot identify the device that caused the failure.

Starting with 0.2.1, for current and previous boots, FixUSB looks for the kernel's `Linux version` banner. Journal rotation can remove that banner and earlier controller failures. If the banner is missing, FixUSB exits 2 with `usb_status=UNKNOWN` and `journal_coverage=START_MISSING`. It keeps observed faults, reports only positive disconnect counts as `observed_disconnects`, and blocks plans, apply and restore. HostGuard receives the coverage warning with any observed fault. UriBus cannot report a clean result. A banner alone cannot rule out gaps later in the journal. Text replay accepts excerpts and stays offline.

Exit 0 means no detected fault or a verified power change. Exit 1 indicates findings. Exit 2 indicates a command, evidence, integration or mitigation error. Review the JSON even on delivery failure. A verified change may already have occurred.

## HostGuard and UriBus

Run the following command from a periodic HostGuard job, in an environment containing the HostGuard Python package. Supply a dedicated, trusted ticket directory and your local UriBus port. Both integrations are optional.

```sh
fixusb --tickets-dir "$HOME/.cache/fixusb/tickets" --uribus-port 18799
```

FixUSB calls `hostguard.tickets.write_tickets` with stable `wellmanifest.hostguard/ticket/v1` identifiers. Repeated polls update matching files. The directory records incidents and does not automatically close them. Controller failures escalate to an operator. No kill action is proposed.

The loopback-only client posts `proc://uribus/eval/record` to `/v1/uribus/call`. A five-minute bucket coalesces identical observations. A changed summary, including a new disconnect count, receives its own key. Each verified power change has a distinct local `operation_id`, so a second change after a restore gets its own receipt. A refused operation during an xHCI outage reports the controller alarm with zero progress. The bus receives a host URN and summary without raw logs or device serials. The local service must authorize the FixUSB principal. The bus records results and cannot grant a write. The package never registers or starts a timer.

### Check the observer environment offline

Before scheduling, use the Python interpreter intended for the observer.
Install FixUSB and the trusted HostGuard distribution in that environment.
From a writable FixUSB source checkout, run the following check.

```sh
python3 -I operations/verify_observer.py
```

The check uses installed packages. It simulates a rotated journal, then adds a
controller outage. It verifies an actual temporary HostGuard escalation and
checks the HTTP requests against a simulated UriBus reply. It does not read
the kernel journal, inspect input, send requests or start a service. Exit 0
confirms offline compatibility only. Check the real scheduler and bus
authorization separately. If the check fails, verify that both imports work
in this interpreter and that FixUSB is at least 0.2.2.

The check repeats a controller alarm in the same five-minute window and adds
a disconnect. Identical retries must match. A changed summary must receive
a new UriBus key and subject event while updating the same HostGuard ticket.
A failure at `changed summary key` means the bus can reject a subsequent
report with HTTP 409. Upgrade the observer before enabling delivery.

## Live pressure context

Run `fixusb --host-health` to sample memory and I/O around a live USB check.
This read-only mode is available starting with FixUSB 0.2.0.
The mode accepts the optional HostGuard and UriBus destinations above. It
excludes historical input and power changes and never generates repair plans.

The JSON field `host_health` records UTC start time and elapsed seconds
(at least one second), available RAM and swap use in KiB, swap-in/out page
deltas, and memory and I/O PSI percentages. PSI measures time stalled during
that window, calculated from Linux cumulative microsecond counters. The USB HID
interface count includes other devices as well as keyboards and mice. The poll
never reads keystrokes. Physical input remains `UNVERIFIED` until an operator
checks keyboard and pointer independently with a fallback input channel.

The window describes the poll. USB warnings can predate it by an hour and
controller faults can predate it by the entire boot. Keep successive JSON
records locally for a before/after comparison. A repeated HostGuard ticket
holds the most recent poll. Neither high swap occupancy nor a matching
timestamp establishes the cause. Fixmem and Fixswap retain their own policies.
The probe reads Linux counters directly and never initiates cleanup or tuning.

Missing counters, regressions and inaccessible USB inventory give null values
and `UNKNOWN` context. A journal failure reports `usb_status=UNKNOWN` without a
disconnect count. Exit 2 takes precedence over findings. Available USB faults
still reach the configured sinks when pressure data is missing. In this mode
the loopback bus is attempted even if the ticket writer fails. The bus receives
a summary and evidence status. Its receipt confirms recording only.

### Optional user timer

Both distributions include `fixusb-observe.service` and `fixusb-observe.timer`
under `share/fixusb/examples` in the installation prefix. Locate the examples
in the virtual environment used for installation with

```sh
python3 -c 'import sysconfig, pathlib; print(pathlib.Path(sysconfig.get_path("data")) / "share/fixusb/examples")'
```

The example schedules a poll one minute after the previous run finishes.
Nothing is enabled at install time. Use a single
scheduler. Avoid running a duplicate job if HostGuard already schedules this
command. The example uses a dedicated private ticket directory. For an
authorized installation, replace `%h/.local/bin/fixusb` with the absolute path to the executable in an
environment with HostGuard installed, check journal access as that user, and
verify one interactive poll first. To record evaluations as well, append
`--uribus-port PORT` to the service command using the authorized local port.

Install both examples under the user's systemd unit directory only after
review. Reload user units, then enable and start `fixusb-observe.timer`.
Inspect the user journal for `fixusb-observe.service` and the ticket directory.
Exit 1 is an observed incident. Exit 2 requires checking the evidence and
delivery results. Disable and stop the timer to end future observations.
Keep the journal private. No automatic remote notification or recovery is
implied by a ticket, a bus acknowledgement or a power setting read-back.

## Targeted mitigation and rollback

Three failed suspend attempts on a port during the current hour qualify an authorized USB hub for inspection. Disconnecting, resetting or re-enumerating that hub or a parent clears eligibility. A controller fault blocks all writes. An eligible hub in auto mode appears in `plans` as a port and a device instance fingerprint.

After reviewing the host, device and power impact, pass one exact value from the live report. The executing account must already have permission to change that hub's power setting.

```sh
fixusb --apply "$binding" --uribus-port 18799
fixusb --restore "$binding" --uribus-port 18799
```

Apply checks the live evidence again, writes `on` to that hub's `power/control` and reads it back. This may increase power use. Keep the receipt. Restore requires the same boot, hub instance and expected setting. A power read-back verifies the setting only. Run a later probe to assess recurrence. If xHCI has stopped responding, preserve the findings and arrange controlled recovery of the host.

## Verify

```sh
python3 -m unittest discover -s tests
```

Hardware writes in tests target a disposable directory. The HostGuard adapter test runs when HostGuard is installed.
