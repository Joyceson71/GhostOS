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

1. Native tray and DBusMenu; further qualify the implemented capture monitor.
2. Native notification history, calendar, window list and workspace dragging, idle inhibition; qualify implemented quick settings, media, audio, brightness and power controls on real hardware.
3. Event-driven service integration, suspend/reboot recovery, accessibility
   and packaging; repeat full feature-equivalent and connected-device tests.
4. Only after qualification, consider supervised native Rust takeover.

The performance numbers describe this smaller core, not feature-equivalent
parity. A prototype passing the memory target does not close the full-panel
release gate.

## Service integration checkpoint

Rust now samples CPU/RAM/identified CPU thermal sensors, maintains a bounded read-only incremental PipeWire capture graph, and creates quick settings on first use. Provider queries run on a background worker while the menu is visible. Volume/microphone, brightness, default MPRIS transport, power profile and DND commands use bounded fixed arguments. Availability controls button sensitivity; failures are not yet reported in the UI. Native notification center and tray are still missing; the notification button launches the existing utility. No physical capture activation or hardware control test has been performed.
