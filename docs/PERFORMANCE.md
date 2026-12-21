# Phase 09: Performance

Run ghost-performance (or ghost-performance --json) for a one-shot report
of usable/available RAM, swap, ZRAM, pressure stall information, one-second
CPU utilization, driver-reported instantaneous GPU activity, previous boot
timings and readable processes ranked by proportional set size (PSS).
Unknown sources stay unavailable. PSS groups use Linux process names, not
application families; inaccessible processes are excluded. The report is
also available through GhostCommand and GhostControl. No background service.

## Shared motion policy

GhostPresence watches the same performance-mode, performance-effective
and phantom-motion preference files as Hyprland. No periodic preference
polling. Explicit on enables motion (72% duration in lightweight mode);
off disables it; auto enables it only in balanced mode. The user-level
GhostControl and GhostHardware utilities must be kept current together.

    ghost-control performance lightweight
    ghost-control motion auto
    ghost-control motion on

The first two commands select lightweight mode without desktop animations.
The last explicitly re-enables motion. Visual controls, shortcuts and
wallpaper artwork remain available. Shorter animation duration reduces
rendering work, not necessarily resident memory.

## Development-machine audit (2026-12-06)

Ryzen 3 7320U, 7224 MiB usable RAM. Initial used RAM 3222 MiB, available
4001 MiB, no swap, negligible memory PSI. GhostPresence PSS 191 MiB,
Hyprland 126 MiB. Firefox subprocesses dominate application memory.
Boot: firmware 3.567s, loader 10.730s, kernel 5.810s, userspace 2.644s,
total 22.752s. man-db ran for 16.927s but was not on the graphical target's
critical chain. No essential services were disabled. The active profile
was lightweight but motion was explicitly on; this was changed to auto.
Live IPC verified panel duration 151ms before and 0ms after, and
Hyprland animations disabled. An on-demand report after deployment showed
3317 MiB used, so no system-wide memory reduction is claimed.

## Administrator work outstanding

The ISO already includes zram-generator and the ghostos-memory package.
The older installed development machine has neither package installed.
Its kernel provides the zram module. After a consistent Arch package
upgrade, an administrator can install zram-generator and use the repository
pkgbuilds/ghostos-memory/50-ghostos.conf as an administrator drop-in under
/etc/systemd/zram-generator.conf.d/ (after checking for existing
configuration). The shipped policy uses LZ4, half usable RAM capped at
4096 MiB, priority 100. Reboot or activate the generated swap unit using
the installed generator's instructions, then verify swapon --show and
zramctl. Compressed swap uses RAM on demand and improves resilience;
it does not magically reduce application memory or increase physical RAM.

The installed GRUB timeout remains eight seconds. The existing guarded
ghost-fastboot script now edits only the recognized visible-menu timeout
block and the matching defaults assignment; it never regenerates the menu.
It refuses unfamiliar headers and preserves all other boot configuration bytes.
Verify actual boot configuration and recovery paths first. The observed
bootloader delay could be reduced by lowering the visible menu countdown,
but no new boot time has been measured. No boot files changed.

Quickshell 0.3.2 reports it was built against Qt 6.12.0 while installed
Qt is 6.12.1. Resolve using a matching package build in a coherent system
upgrade; never downgrade individual Qt libraries or partially upgrade Arch.
These privileged changes and a clean idle benchmark without browser/remote
connector require a separate controlled maintenance session.

## Stabilization policy (2026-12-08)

Default Waybar CPU polling is 15 seconds, RAM/network/backlight 30 seconds,
and DND status 60 seconds (right-click still refreshes on action).
The previous intervals were 10, 20, 15, 10 and 30 seconds respectively.
The scheduled query count drops from 21 to 11 per minute for these five
modules combined. This is a nominal cadence comparison, not a measured
wake-up or battery-life improvement; modules may also update on events.
The installed machine already has active ZRAM and negligible memory
pressure. Keep swap, portals, audio, network, accessibility and security
services intact. Never use cache dropping as a memory optimization.

For a stable release measure cold boot and idle RAM/CPU on clean guest and
physical installations, record hardware and workload, and compare several
runs rather than single snapshots. Suggested targets on the 8 GB reference
laptop: idle memory below 1.2 GiB, idle CPU median below 2%, zero sustained
memory PSI under a light developer workload, and boot below 18 seconds
without sacrificing recovery access. These are targets, not achieved results.

### Repeatable foreground benchmarks

    ghost-performance --benchmark --samples 10 --interval 1 --workload "Clean idle" --json
    ghost-performance --benchmark --samples 10 --interval 1 --workload "Firefox and editor" --json

Use the same workload and sample settings before and after a change. The
report records every sample and median/min/max CPU, RAM, swap and memory
pressure values. The sample count and duration are bounded, unavailable
metrics remain null, and nothing continues running after the command exits.
Only label a benchmark idle when the machine is actually idle. This report
does not itself certify the candidate's boot, GPU or battery performance.

### Installed SSD maintenance

Fresh installations enable the distribution-provided weekly fstrim timer
when present. No immediate discard is run by the installer. The upstream
service skips unsupported filesystems; test the installed unit on supported
hardware before release. For an existing installed machine, review
`lsblk -D` and the packaged unit, then an authorized administrator may
enable periodic maintenance with `sudo systemctl enable --now fstrim.timer`.
This is a maintenance setting, not a measured speedup.

## Hardware power and CPU audit (2026-12-09)

    ghost-performance --power-audit
    ghost-performance --cpu-probe --seconds 5

The read-only audit lists CPUFreq policies, reported instantaneous and
average frequencies, driver, governor, EPP, boost, temperatures and
power supplies. The explicit load probe pins a bounded 2–8 second Python
workload to one available logical CPU and samples every 0.5 seconds.
It refuses to start without a recognized CPU temperature sensor below
80 C and terminates if the sensor disappears or reaches that threshold.
It reports CPUFreq observations, workload throughput and CPPC delivered
performance (reference_perf times delivered-counter delta divided by
reference-counter delta). CPPC performance is an abstract scale; counter
wraps/resets and missing readings stay unavailable. No privileged writes,
CPU tuning, thermal-limit bypass or persistent stress process.

Reference laptop: AMD Ryzen 3 7320U, AC online, full battery, performance
governor/EPP, boost enabled, amd-pstate active, CPU temperature 42–43 C.
A five-second pinned workload remained near 399 MHz in scaling_cur_freq
and cpuinfo_avg_freq. The observed CPPC delta is consistent with the low
reported performance. Policy minimum is approximately 1100 MHz, maximum
4152 MHz. This establishes a low-performance observation under a short
load, not its underlying cause. Kernel/firmware/charger/board diagnostics
remain necessary. Keep the current thermal and electrical protections.

References:
- https://docs.kernel.org/admin-guide/acpi/cppc_sysfs.html
- https://docs.kernel.org/admin-guide/pm/cpufreq.html
- https://docs.kernel.org/admin-guide/pm/amd-pstate.html

### Reversible AMD driver compatibility trial

On the reference Acer One Z14-55M (BIOS Acer P21-A15, 2025-11-19),
kernel 7.3.7-arch1-1, both balanced and performance profiles gave a
median 399.27 MHz during identical three-second pinned workloads.
CPPC delivered performance remained 16. The initial performance profile
was restored. No firmware or kernel settings were changed. Active
amd-pstate remains in use.

Save a baseline using the upgraded probe (schema 2):

    ghost-performance --cpu-probe --cpu 0 --seconds 5 > ~/ghostos-cpu-active.json

For a one-boot trial, save open work and reboot manually. At the GRUB
menu select the usual GhostOS entry and press e. Append only
amd_pstate=passive to the Linux kernel line; remove a pre-existing
amd_pstate argument if present rather than adding a conflicting option.
Boot with Ctrl+X or F10. This edit is temporary. Do not edit /etc/default/grub
or regenerate grub.cfg for this trial.

After login, keep the AC adapter connected and the workload comparable.
Verify driver mode before collecting the new report:

    cat /sys/devices/system/cpu/amd_pstate/status
    cat /sys/devices/system/cpu/cpufreq/policy0/scaling_driver
    ghost-performance --cpu-probe --cpu 0 --seconds 5 > ~/ghostos-cpu-passive.json
    ghost-performance --compare-probes ~/ghostos-cpu-active.json ~/ghostos-cpu-passive.json

Compare throughput as well as frequency: reported clock readings can
differ between drivers. Return to the ordinary boot entry on the next
reboot; there is no persistent change to undo. If passive mode does not
improve throughput, investigate official vendor firmware and hardware
support rather than forcing frequencies, disabling protections or writing
to SMU/MSR/EC registers. If the trial fails to boot, restart and select the
unchanged normal entry. The fallback initramfs uses the same kernel and
is not an independent kernel-version comparison. An LTS kernel comparison
would require a separate reviewed administrator installation.

No trial boot or persistent driver selection was performed by this audit.

## Desktop efficiency follow-up (2026-12-09)

The development host reached graphical.target in 2.802 seconds of
userspace, 17.683 seconds total firmware-to-target timing. man-db.service
reported 17.875 seconds in blame, but was inactive and not in the
graphical target critical chain; no maintenance timer was disabled.
ZRAM was active with no allocated swap usage at sampling. No system
or user units had failed and Hyprland reported no config errors.

GhostEye now samples only while its window is mapped and focused.
When focus is lost the current data is marked stale, in-flight results
are ignored, and the next focused observation starts a new rate
baseline instead of averaging across the inactive period. No traffic
or interface settings are changed. GhostFetch bypasses wallpaper
resolution, image caching and terminal size probing for piped output,
SSH and non-Kitty terminals; local graphical fetch remains unchanged.
The CPU-frequency and microphone hardware trials remain pending.

Five paired piped-output wrapper measurements with a no-op Fastfetch
stub gave median 128.69 ms before and 22.59 ms after (roughly 82%
less wrapper overhead). This excludes real Fastfetch execution and is
not a terminal startup or whole-system speedup claim.

## 2026-12-22: Rust stability qualification

Reference Ryzen 3 7320U laptop (7224.7 MiB usable RAM), candidate 8ef3b27.
Offline release build, Clippy, formatting and all 10 Rust unit tests passed.
The GhostRestore disposable fixtures passed, including explicit exact rollback,
legacy compatibility and recovery after an injected failure following deletion.

The existing nested Hyprland harness completed with exit status 0 on the
physical laptop, using private configuration and D-Bus, a 665x692 window
and an additional virtual headless output. It verified the Rust surface,
workspace updates, running-window counts, StatusNotifier lifecycle, native
calendar, notification history, quick settings, fixture MPRIS play/pause,
output hotplug/removal, theme refresh, shutdown and restored nested Waybar.
Private service activation warnings were present; real microphone/camera,
physical display hotplug and installed-session takeover were not qualified.

Each panel trial used a five-second warmup and 25 one-second samples.

| Trial | CPU (% of one core) | Panel PSS (MiB) | Panel RSS (MiB) | Startup/hotplug (s) |
| --- | ---: | ---: | ---: | ---: |
| Single nested output, before menu use | 0.16 | 10.03 | 37.59 | 0.168 |
| Dual nested outputs, after menu use | 0.12 | 11.83 | 39.77 | 0.348 |

Tree CPU and PSS matched the panel readings in these trials. Both meet the
prototype targets of <0.5% one-core idle CPU and <30 MiB PSS. Compositor and
external services excluded; no matched pre-change run or battery result, no
claim of total OS memory improvement. Rust remains opt-in.

A separate 10-second foreground measurement after the nested test, in the
ordinary physical desktop session (not controlled idle), showed median CPU
2.5%, RAM used 3651.15 MiB, available 3573.5 MiB, swap used 1.7 MiB, and
memory PSI some/full avg10 both 0.0. The installed kernel and bootloader were
not changed. A controlled cold physical idle baseline remains outstanding.

### Motion-enabled Rust panel

The 150 ms animated stylesheet and GTK popover policy were qualified on the
same laptop in the nested desktop. The 25-second single-output trial measured
0.199% one-core CPU and 9.99 MiB PSS; the dual-output trial measured 0.08% CPU
and 11.61 MiB PSS. Both are below the prototype targets. These are idle panel
measurements, not animation-frame throughput or whole-system measurements.
The final revision additionally shows only popover contents before invoking
GTK's animated popup; that revision passed a separate functional-only nested
run (including calendar and quick settings open/reuse and 150/0/108/0 ms
policy changes), 11 Rust unit tests, formatting, Clippy and release build.
No controlled repeat benchmark on that final minor popover adjustment.
