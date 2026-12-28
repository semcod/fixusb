# FixUSB

Diagnose Linux USB failures and keep one affected hub awake when autosuspend repeatedly fails. FixUSB never resets a controller, unbinds a driver, flashes firmware or injects input.

## Install and inspect

Install the published package with `python3 -m pip install fixusb` when available. To install from source, run from the repository root with Python 3.11 or newer. Live monitoring requires systemd journal access and Linux sysfs.

```sh
python3 -m pip install ./packages/fixusb
fixusb
fixusb --previous
fixusb --replay kernel.txt
```

The default command inspects the current boot. Device warnings cover the last hour. xHCI failures remain visible for that boot. The previous boot and single-boot text replay are offline diagnostics. Use `journalctl -k -b -1 -o short-monotonic --no-hostname` for timestamped input. A controller failure includes the number of USB disconnects seen within two seconds across the host. Timing alone cannot identify the device that caused the failure.

Exit 0 means no detected fault or a verified power change. Exit 1 indicates findings. Exit 2 indicates a command, evidence, integration or mitigation error. Review the JSON even on delivery failure. A verified change may already have occurred.

## HostGuard and UriBus

Run the following command from a periodic HostGuard job, in an environment containing the HostGuard Python package. Supply a dedicated, trusted ticket directory and your local UriBus port. Both integrations are optional.

```sh
fixusb --tickets-dir "$HOME/.cache/fixusb/tickets" --uribus-port 18799
```

FixUSB calls `hostguard.tickets.write_tickets` with stable `wellmanifest.hostguard/ticket/v1` identifiers. Repeated polls update matching files. The directory records incidents and does not automatically close them. Controller failures escalate to an operator. No kill action is proposed.

The loopback-only client posts `proc://uribus/eval/record` to `/v1/uribus/call`. A five-minute bucket coalesces repeated observations. The bus receives a host URN and summary without raw logs or device serials. The local service must authorize the FixUSB principal. The bus records results and cannot grant a write. No timer is installed by the package.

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
