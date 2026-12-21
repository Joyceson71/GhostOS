# Luna OS 0.6.0-alpha implementation state — 2026-12-16

This is local source qualification, not an installed-system upgrade. Existing uncommitted work was preserved.

## Desktop
- PASS (source/fixtures): Haunt, Spectre Core, Holy Darkness, Luna Drift, Corpsefield, Celestial Phantom in exact order. Ctrl+Alt+W advances, Ctrl+Alt+Shift+W reverses; Super+Alt+T selects. Ten complete six-theme forward cycles and reverse cycle passed.
- PASS (fixtures): GhostProfiles replaces old command, launcher and binding, retains rituals.json storage; migration backups/rollback and exact legacy binding replacement. Existing system-installed legacy launcher retirement and package upgrade remain untested.
- PASS: all six original wallpaper SHA-256 hashes and five restored historic blobs. Renderer uses original path without display-sized transcoding; serializes rendering with a runtime lock. Thumbnails remain a separate explicit cache. Login restoration path exists; actual reboot/resume and multi-monitor testing pending.
- PASS (fixtures): theme-transaction.py stages generated files, validates JSON/Lua, checks concurrent edits, publishes individual files atomically with active-theme marker last, and rolls back on failure. Symlink refusal and injected failure pass. This does not guarantee a multi-file atomic commit after SIGKILL or power loss.
- PASS (fixtures and isolated graphical session): GhostShell supervisor prevents duplicate ownership, restarts Waybar, supports explicit native trial/restart and fallback on native child termination. Session-aware process lookup checks runtime directory and display; pidfd-backed signals prevent cross-session process retirement. Waybar remains default. Temperature module added at 30-second interval.
- EXPERIMENTAL: native GTK panel now fits 665px nested output (641x40, previously overflowing at 1284x52). Compact launcher/window controls, calendar popover, ten workspace controls, quick settings and per-monitor panel lifecycle implemented. Real nested add/remove of HEADLESS-1 passed. Monitor-local active and occupied workspace indicators now resolve GDK output geometry against Hyprland monitor state, with ambiguous geometry rejected. Shared asynchronous read-only telemetry reports audio/microphone, brightness, network, Bluetooth, memory and battery. Nested dual-output state and event tests passed; host audio query works, but isolated audio service is unavailable. CPU delta sampling and identified CPU hwmon temperature, monitor-local running-window popover/count, explicit volume/mute and brightness controls, basic native StatusNotifier tray, optional saved native-shell mode and native resume refresh now implemented. Private-bus tray registration, activation/context forwarding, and disconnect fixtures pass. Actual nested window focus/count, tray registration/removal, saved-mode supervisor restart, and five simulated logind resume events pass. Phase 3 adds bounded tray pixmaps and GTK DBusMenu, MPRIS transport, PipeWire capture indicators, Dunst history/DND, power profile controls, an explicit logind idle lease, root-disk usage, and remaining utility shortcuts. Capture polling is independent at five-second intervals and incomplete graphs are marked unavailable/partial. Workspace drag-and-drop and a keyboard-accessible move selector are implemented; the shared move command passed on a real disposable window. Phase 4 adds actual Wayland idle-inhibit v1 leases on mapped GTK panel surfaces, independent of logind. Nested ext-idle-notify test proves suppression and release. In-panel GTK gesture drag now moves a disposable window using real virtual-pointer events; Tab focus and Escape dismissal pass with virtual keyboard events. Physical pointer interaction, full assistive-technology qualification, controlled camera/microphone tests, physical audio/brightness interaction, actual suspend/reboot, real application tray interoperability and production parity remain outstanding. Native idle CPU and PSS exceed Waybar in comparative tests; performance optimization is required.
- PASS (nested Linux, not candidate ISO): actual ghost-theme switching and original wallpaper display on six themes; 50 sidebar IPC reveal/hide cycles with mapped/unmapped surfaces, supervisor restart, native takeover/fallback and virtual monitor hotplug. Actual pointer hover, physical displays, reboot persistence, five suspend/resume cycles and complete installed desktop acceptance remain UNTESTED. See TEST_RESULTS.md.

## Build and release
- Candidate metadata and documentation set to proposed 0.6.0-alpha. Obsidian distribution branding retained.
- Public CI adds sanitizer-backed IOMMU parser fuzz checks with failure propagation. Manual dedicated self-hosted workflows defined for independent KVM testing and signed-input distribution build/provenance; workflow syntax checked locally, hosted execution not exercised. Distribution GUI/installer testing still requires separate candidate-specific execution.
- Strict split reconstruction helper and tamper fixtures; BUILD-INFO.json and RELEASE-NOTES.md included in signed metadata staging. No actual signing or release assets created.
- BLOCKED: missing signed package repository and four detached package signatures. Existing clean-tree and trust checks retained.
- Independent kernel source unchanged in this qualification. Previous independent development version 0.0.41 compiled; 23 QEMU test cases passed. Original physical core boot remains operator-confirmed, not full device qualification.
- No installed configuration, primary bootloader, partitions, USB or firmware modified. No GitHub changes made.

## Phase 5 optimization

- Shared debounced Hyprland event feed and snapshot; D-Bus invalidation and bounded query cache with expiry and in-flight invalidation protection. Audio/brightness still use bounded reconciliation and refresh on menu open; CPU/thermal remain sampled.
- Persistent incremental read-only PipeWire graph monitor discards unrelated metadata, marks incomplete graphs unavailable/partial, retries disconnected service and shuts down on graceful panel termination. Host initial graph agrees with one-shot capture classification; no recording or device activation performed.
- Shared GTK CSS provider and file monitor; unchanged telemetry, service, privacy and workspace presentation skipped. Native idle CPU improved in short nested benchmarks; PSS target not achieved. See TEST_RESULTS.md.
- Waybar remains default; physical qualification and authenticated release inputs remain outstanding.

## Phase 6 lazy GTK construction

- Calendar, running-window contents and quick-settings widgets now constructed on first map and reused. Tray, workspace and privacy state remain live; Wayland idle protocol support initialized on first quick-settings opening. Shared periodic telemetry intervals are 15/30 seconds with event invalidation and on-open refresh.
- Targeted nested input regression verified first-use controls, no premature construction, reopen reuse, actual keyboard focus and workspace drag. CPU reduced in single-output benchmark; two-output CPU and PSS target remain outstanding. See TEST_RESULTS.md.

## Phase 7 idle-path optimization and physical preview

- Regular closed-menu telemetry samples now use direct proc/sysfs readings without repeated secondary CLI queries. Initial sample, relevant D-Bus events, control actions, menu opening and 60-second reconciliation refresh external providers. CPU/memory/temperature/battery remain sampled; capture monitoring stays active.
- Persistent PipeWire graph worker uses an interruptible blocking selector after initialization; recomputes privacy state only for changed graphs. Read-only host graph comparison and shutdown passed.
- Both longer single/dual-output nested trials met the <0.5% one-core CPU target. Panel PSS remains above 30 MiB. Measured anonymous/heap mappings dominate PSS; further memory profiling needed.
- Physical nonexclusive preview mapped on actual Acer output at 1342x40 and cleaned up, with Waybar unchanged. Not a native takeover, installed candidate, interaction, suspend or reboot test.

## Phase 8 physical takeover and deferred service polling

- Regular native panel defers secondary desktop service queries while quick settings is closed; refreshes on opening and relevant visible-service events. Trace mode retains regression observability.
- Prior temporary physical takeover and Waybar recovery succeeded. Actual physical suspend/reboot persistence and production acceptance remain pending. Memory target not met by Python panel.

## Experimental Rust shell

- Source: desktop/rust-shell; offline build via scripts/build-rust-shell.sh. Rust core uses existing GTK3/Wayland layer-shell C ABI plus JSON-GLib and one shared compositor event worker. Theme, clock, battery, workspace state/count, monitor lifecycle, explicit utility launch and signal cleanup implemented. No Python resident core or Cargo dependencies. Manual ABI bindings require further ownership/safety review.
- Nested tests meet core memory and CPU targets, and physical nonexclusive preview passed. Exclusive Rust is test-harness-only. Port remaining capture, tray, media, notifications, quick settings, workspace gestures, accessibility and idle/sleep features before production comparison or integration with the supervisor/package.

### Rust service integration

- Rust CPU/RAM/thermal telemetry, incremental read-only capture graph, lazy quick settings, bounded audio/brightness/media/power/DND controls and provider availability are implemented. Real nested MPRIS pause and quick menu reuse passed. Idle PSS remains below target for this incomplete port. No default supervisor or package change.

### Rust tray/history/calendar integration

- Basic native StatusNotifier watcher, owner-validated registration and async item metadata, plain-text tray list, activation/context forwarding, native Dunst history, calendar and bounded asynchronous control feedback. Separate secondary-service tabs prevent the previous scrolling interaction regression. Eight Rust unit tests and actual nested D-Bus/GTK regressions pass. Not complete Python parity; keep exclusive Rust test-only.
