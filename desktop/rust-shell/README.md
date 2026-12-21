# GhostShell Rust core (experimental)

This crate is a local architecture prototype, **not a replacement for the
production Python native panel or Waybar**. The goal is to establish the
compiled GTK3 baseline before porting the complete feature set. It uses Rust
2024, GTK3, GTK Layer Shell, GLib/GObject, ATK and JSON-GLib through their C ABI.
No third-party Cargo crates, network downloads, Python interpreter or Python
helper daemon are required for idle rendering. The ABI bindings are manually
maintained and need further ownership/lifetime review before release.

## Build and test

From the repository root on native Linux with Rust, rustfmt, Clippy and the
development libraries available:

```bash
bash scripts/build-rust-shell.sh
GHOST_TEST_RUST=1 dbus-run-session -- python -B scripts/check-desktop-runtime.py "$HOME/ghost-release-audit/rust-desktop-next"
```

The binary is generated at `build/rust-shell/release/ghostshell-rust`. Run
without arguments for an explicit, nonexclusive preview. Exclusive mode
(`--native`) is restricted to the disposable nested test harness. The
existing supervisor continues using the Python native panel when requested,
and Waybar remains its default. This prototype is not included in the
distribution package or authenticated ISO.

## Implemented

- Single resident Rust process with GTK rendering and one shared IPC worker.
- Layer-shell rendering, theme token validation and refresh, monitor-local
  active/occupied workspace markers and window counts, hotplug, battery
  percentage and clock.
- Fixed-argv launcher, window switcher, battery and GhostCenter buttons that
  reuse existing utilities on explicit activation. These may launch Python
  applications on demand; they are not part of idle panel memory.
- Graceful shutdown and signal/GTK resource cleanup.

## Porting priorities

1. Complete tray icon pixmaps and DBusMenu; qualify real application activation and capture monitoring.
2. Native window list and workspace dragging, idle inhibition; qualify implemented calendar, notification history, quick settings, media, audio, brightness and power controls on real hardware.
3. Event-driven service integration, suspend/reboot recovery, accessibility
   and packaging; repeat full feature-equivalent and connected-device tests.
4. Only after qualification, consider supervised native Rust takeover.

The performance numbers describe this smaller core, not feature-equivalent
parity. A prototype passing the memory target does not close the full-panel
release gate.

## Service integration checkpoint

Rust now samples CPU/RAM/identified CPU thermal sensors, maintains a bounded read-only incremental PipeWire capture graph, and creates quick settings on first use. Provider queries run on a background worker while the menu is visible. Volume/microphone, brightness, default MPRIS transport, power profile and DND commands use bounded fixed arguments. Availability controls button sensitivity; failures are not yet reported in the UI. The following integration checkpoint adds native notification history and a basic tray; the existing notification utility remains available. No physical capture activation or hardware control test has been performed.

## Tray, history and calendar checkpoint

The compiled panel owns the StatusNotifier watcher only when its name is unclaimed in exclusive test mode. Registration checks the D-Bus caller ownership; item metadata is fetched asynchronously and disconnected owners are removed. Quick settings has separate Controls, History and Tray tabs, bounded history rows, native action results and a lazy native calendar. Tray titles and activation/context forwarding are implemented; pixmaps and full DBusMenu rendering remain missing. The isolated fixture verifies registration, spoof rejection, passive/active updates and disconnect, not every application activation. The existing Python/Waybar fallback remains unchanged.

## Compositor refresh stability

Workspace and monitor snapshots retain the last valid result when the
Hyprland commands fail, return invalid JSON, or return an invalid monitor
record. The displayed state may therefore be temporarily stale; a successful
refresh replaces it, including a legitimate empty monitor array. Event-driven
queries are separated by at least 250 ms after a successful query pair and
2 seconds after a failed pair. A 30-second periodic reconciliation remains.
Socket reconnects reset partial event data. Workspace row pointers are collected once
per snapshot instead of rebuilding the row list for every monitor.

These are query-cadence limits, not measured idle CPU or battery savings.
The experimental Rust panel remains opt-in; the installed desktop and
production fallback are unchanged. The offline Rust build and nine unit
tests cover the parser and refresh timing boundaries. Physical desktop
integration and measured before/after performance remain pending.

## Event-driven quick-settings worker

The provider worker blocks on a bounded coalescing notification channel while
all quick-settings menus are closed. Visibility transitions and completed control
actions wake it; while open, a four-second refresh remains for external changes.
Dropping the UI sender wakes the worker for shutdown. The GTK UI timer and
five-second CPU/RAM/temperature reads remain periodic. This removes the closed
menu's four scheduled worker wakeups per second, not all shell wakeups.

## Lightweight desktop motion

GTK3 handles workspace selection/occupancy, hover and focus color/border
transitions. Quick settings and calendar use native GtkPopover opening and
closing; no custom perpetual animation loop is used. The shared motion policy
is read alongside the existing five-second appearance refresh:

| Mode | Motion preference | CSS transitions | Native popovers |
| --- | --- | ---: | --- |
| Balanced | auto/on | 150 ms | GTK defaults |
| Lightweight | auto | 0 ms | disabled |
| Lightweight | on | 108 ms | GTK defaults |
| Any | off | 0 ms | disabled |

Auto performance mode follows performance-effective. The native popover
duration is GTK-controlled, not the CSS duration. Policy changes may take
one existing appearance refresh interval to be applied. Preferences can be
set using the existing ghost-control performance and motion commands.
The GTK animation property is applied within the Rust process only.

The nested qualification checks the actual GTK settings property and
stylesheet acceptance, plus calendar/quick settings creation and reuse.
For functional-only repeat runs, set GHOST_RUST_SKIP_BENCHMARK=1 alongside
GHOST_TEST_RUST=1; the default harness still includes both idle trials.
