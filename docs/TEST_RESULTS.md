# GhostOS local qualification evidence — 2026-12-16

Host: Acer One Z14-55M, installed Arch Linux 7.3.8-arch1-1. Logs: ~/ghost-release-audit/. Source base: a6e0863; dirty local source, not a published build.

| Status | Command / evidence | Result |
| --- | --- | --- |
| PASS | bash scripts/validate-release.sh --source-only | Initial 186/186; later complete runs 188/188 and 190/190 (baseline-source.log, final-source.log, source-continued.log). |
| FAIL | bash scripts/validate-release.sh --full | 192 pass, six fail (final-full.log), all signed repository/package checks. |
| PASS | bash scripts/check-build-host.sh (unsigned consistency subsection) | Four unsigned packages match expected contents; overall command blocked. |
| BLOCKED | bash scripts/build-iso.sh | Exit 1 before mkarchiso; same missing authenticated inputs (build-iso.log). |
| PASS | sha256sum -c scripts/original-wallpapers.sha256 | All six originals; five Git blobs separately matched restoration commit 2562cb78. |
| PASS | python -B scripts/check-themes.py | Ten forward cycles, reverse cycle, generated themes, contrast checks in fixtures. |
| PASS | python -B scripts/check-theme-transaction.py | Staging failure and publication failure rollback, symlink rejection. |
| PASS | python -B scripts/check-shell-lifecycle.py | Singleton, restart, native failure/fallback and cleanup using fake panel commands. |
| PASS | python -B scripts/check-ghost-profiles.py; desktop migration/package fixtures | Private profile storage, launch planning, reversible legacy migration and packaging. |
| PASS | python -B scripts/check-release-assets.py | Synthetic split reconstruction, digest, order, extra part and symlink rejection; added after the above complete validation runs. |
| PASS | python -B scripts/check-release-architecture.py | Release gate and metadata fixture regressions. |
| PASS | python -B scripts/sync-profile.py; git diff --check | Managed overlay consistent; no whitespace errors. |
| PASS | make -j2 BUILD=build/release-060 check iso graphics-iso system-image; make -j2 BUILD=build/release-060 baremetal-iso (kernel/independent) | Fresh independent kernel images. |
| PASS | Python QEMU functional harness (kernel-functional.log) | BIOS and UEFI: core, storage, graphics, USB, network; 10/10. |
| PASS | kernel/independent/smoke.sh (kernel-defensive.log) | BIOS and UEFI test/panic/write/rodata/nx/null, 12/12. ISO hashes unchanged. |
| PASS | install_smoke.py (kernel-install.log) | Disposable independent disk, cold boot, preserved root during staged upgrade, rollback, damaged GPT rejection, 1/1. |
| PASS (operator report, prior image) | Earlier independent bare-metal core boot on Acer | Operator saw expected output; no captured serial transcript. Not physical storage/USB/network driver acceptance. |
| PASS (inventory only) | lsblk, lspci, DMI, power supply and process checks | Installed Linux enumerates Radeon 610M, RTL8821CE, BIWIN NVMe, AMD IOMMU, USB/audio and AC/battery; one Waybar process observed. |
| UNTESTED | Distribution candidate live/installed/recovery, physical driver tests, physical hover behavior, 5 suspend/resume, reboot persistence and full native GUI parity | Candidate ISO not available. |

## Independent artifacts (not the GhostOS distribution ISO)

Directory: ~/GhostOS/kernel/independent/build/release-060/

| Filename | Exact bytes | SHA-256 |
| --- | ---: | --- |
| ghost-native.iso | 34170880 | 5bc952704dc0004d4b0c31d52fba4f4b6fa8bfce58a4845d0720c7baf4271400 |
| ghost-graphics.iso | 34170880 | 63fb1a90a244b3eb4814778277aa6df4a135e52a9ff169b15dd0115f1de0bd9e |
| ghost-baremetal.iso | 34170880 | b911300d2f917221f48bba0f6fe36f0c1f44caf8839461771752704e4317616e |
| ghost-system.raw | 71303168 | fa35563b49f650d235363d9b2eb64e830eb02644ce79684ebb89fa06bba04490 |

23 independent kernel QEMU cases passed. These artifacts do not satisfy the distribution release gates. Actual v0.6.0-alpha ISO and checksum: unavailable.

## Six full validation failures
Repository signature; local repository inventory; missing detached signatures for calamares-3.4.2-2-x86_64.pkg.tar.zst, ghostctl-0.6.0-1-any.pkg.tar.zst, ghostos-memory-0.1.0-1-any.pkg.tar.zst, linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst.


## Continued desktop runtime qualification

- BLOCKED: scripts/check-build-host.sh --signer: authorized project signing key unavailable on this Linux host. No matching saved package/database signatures found within searched home directories. No key creation, import or signing attempted.
- FAIL then PASS: first isolated Hyprland run identified native panel overflow (1284x52 on 665x692 output). Compact controls fixed this to 641x40.
- PASS: dbus-run-session -- python -B scripts/check-desktop-runtime.py ~/ghost-release-audit/nested-desktop-3. Actual ghost-theme, ghost-render-wallpaper and ghost-shell tools; six theme/wallpaper switches, 50 sidebar IPC show/hide cycles with real mapped surfaces, supervisor singleton/restart, native takeover, virtual output add/remove, fallback and recovery after terminating native child. Seven PNG screenshots captured from nested compositor only. Existing host compositor/panel/notification/wallpaper process identities unchanged.
- PASS: scripts/check-ghost-palette.py now uses actual same-session and foreign-session sentinel processes; renderer retires only the matching process after successful image handoff, leaves both other-session and failed-handoff processes alive.
- LIMITATION: nested session has a private D-Bus, no working PipeWire integration, and no full login, installer, physical suspend, or reboot. D-Bus activation and AT-SPI warnings recorded; GUI layers and runtime checks passed nevertheless. Sidebar IPC cycles are not physical mouse-hover tests. The distribution release remains BLOCKED.

## Native GhostShell telemetry and monitor-local state

- PASS: python -B scripts/check-native-state.py; malformed, absent and out-of-range telemetry values; volume/mute, connection type, battery, brightness, Bluetooth and memory fixtures; independent monitor geometry including rotation, scale and ambiguity.
- PASS: read-only host telemetry queries, including audio/microphone on installed Linux.
- FAIL then PASS: nested-desktop-4 exposed diagnostic monitor-name shadowing; corrected and reran. nested-desktop-5 passed six theme/wallpaper switches, 50 sidebar IPC cycles, singleton/restart, native rendering (641x40), second virtual output lifecycle, explicit fallback and native process termination recovery. Monitor state matched WAYLAND-1 workspace 1 and HEADLESS-1 workspace 2, then workspace 9 and 2 after a real compositor event. Background telemetry delivered all eight expected fields. Nested audio/microphone were explicitly unavailable (private session lacks working PipeWire). Logs/screenshots: ~/ghost-release-audit/nested-desktop-5/ and nested-desktop-5.log.
- LIMITATION: geometry matching is conservative; mirrored or ambiguous geometry does not produce a workspace indicator. Physical monitor, mouse hover, popup controls, suspend/resume, reboot persistence and candidate ISO tests remain pending. Original active desktop process identities unchanged.
- BLOCKED: authorized release signing key remains unavailable. No changes to signature enforcement.
- PASS: complete source validation, 191 passed, zero failed (source-native-state.log).

## Native GhostShell phase 2

- PASS: CPU counter delta and reset, identified CPU thermal sensor, running-window/address validation, bounded controls and backend failure fixtures in check-native-state.py. Host read-only samples verified CPU load/temperature and audio. No physical volume or brightness changes made.
- PASS: dbus-run-session -- python -B scripts/check-native-tray.py; existing watcher ownership preserved, owner spoof refused, registration/deduplication, named icon/title update, Activate/ContextMenu forwarding and disconnect. DBusMenu, pixmap-only icons, and application interoperability across watcher restarts remain incomplete.
- PASS: nested-desktop-6 graphical runtime: six themes, 50 sidebar IPC cycles, native tray fixture registration/removal, real window indicator/focus/removal, CPU 18%, temperature 60.5 C, memory 51%, battery 100%, two virtual outputs, persisted mode restored on supervisor restart, explicit and crash fallback.
- PASS: nested-desktop-7, private simulated system bus: five PrepareForSleep(false) events invoked actual native recovery handler. No physical suspend performed. Full graphical regressions repeated successfully; network/Bluetooth/audio intentionally unavailable on isolated bus.
- PASS: persistent preference failure resets saved classic mode and safe-mode marker; normal native trial remains explicit. No physical reboot or login tested.
- CI: added private D-Bus tray fixture to source-validation workflow; local test passes; remote execution pending.
- BLOCKED: authorized signing key absent. Full distribution ISO and Waybar parity remain outstanding. Host active desktop process identities unchanged.
- PASS: source validation 191/191, zero failures (source-native-phase2.log). Independent tray D-Bus fixture additionally passed.

## Native GhostShell phase 3

- Preserved pending local phase-3 work from the review checkout. Initial nested-desktop-9 DBusMenu fixture failed; nested-desktop-10 and refreshed nested-desktop-11 passed.
- PASS: check-native-services.py, including media selection, malformed/partial PipeWire graph handling, notification history, disk usage, microphone action and validated window-move command.
- PASS: isolated D-Bus fixtures check-native-tray.py, check-native-media.py and check-native-idle.py. Real protocol requests verify tray pixmap conversion and ownership, MPRIS playback/track commands, and acquisition/release of an idle-only Unix FD lease. No host settings changed.
- PASS: nested-desktop-11 full graphical regression: all six themes, 50 sidebar IPC cycles, tray registration/removal, standalone GTK DBusMenu layout and remote action, native media and notification delivery, real window focus/move/removal, virtual output lifecycle, CPU telemetry, five simulated logind resumes, persisted mode and explicit/crash fallback. Native surface 641x40 on 665x692 output.
- Host read-only checks detected audio capture via matching PipeWire links, supported power profiles, and root disk usage; the test did not activate recording or change any device or power setting. No global camera/microphone assurance is implied.
- LIMITATIONS: nested private system bus cannot qualify real audio, capture, power and Bluetooth services. Mouse drag gestures and keyboard accessibility not exercised end-to-end. DBusMenu fixture exercises GTK library rather than every application menu through the panel. Idle lease does not inhibit compositor blanking. Physical suspend/reboot and candidate ISO still untested.
- Added playerctl and libdbusmenu-gtk3 build dependencies; locally installed packages verified. CI protocol fixtures configured, remote execution pending.
- BLOCKED: signing key unavailable. Waybar remains default; no host modifications or pushes.
- PASS: final complete source validation 192/192, zero failures (source-native-phase3-final.log).

## Native GhostShell phase 4

- PASS: native Wayland idle-inhibit v1 uses the existing GTK Wayland surface and private event queue. Nested ext-idle-notify test suppressed a 1.2-second idle timeout during the held inhibitor and delivered it after release; explicit surface lease removal passed (nested-desktop-12 and -16). Separate logind idle inhibition retained. No actual host idle or sleep configuration changed.
- PASS: nested-desktop-12 complete six-theme and 50 sidebar cycles, protocol and media fixtures, virtual hotplug, five simulated resumes and fallback. Later nested-desktop-13 sidebar hide timeout occurred; targeted input mode stops the hover sidebar and uses Haunt rather than retesting all six themes.
- FAIL then PASS: initial pointer test did not detect the GTK popover, corrected map/unmap tracing. nested-desktop-15 passed real keyboard Tab focus and Escape dismissal but native data-device drag failed to move the window. Replaced it with an in-panel Gtk.GestureDrag and validated bounded drop target/window identity. nested-desktop-16 passed actual virtual-pointer drag to workspace 8, Tab/Escape, window focus/removal, idle protocol, tray/menu/media/notification, virtual hotplug, saved-mode restart and both fallbacks. Full screen-reader and physical input acceptance pending.
- PASS: four alternating idle benchmark trials (classic/native/native/classic, same Haunt theme and nested single output, private D-Bus, 8s warmup, 20.17s sampling per trial). CPU one-core utilization including reaped subprocess CPU: Waybar 0.149% both trials; native 2.082% and 2.033% (average 2.058%). RSS median per trial: Waybar 70.96/70.93 MiB; native 71.58/71.60 MiB. PSS median: Waybar 25.36/25.44 MiB; native 35.78/35.84 MiB. Measurement preceded the final drag-gesture revision; excludes compositor and persistent external services, and not a full installed candidate benchmark. Raw JSON: ~/ghost-release-audit/native-benchmark-1/benchmark.json. Native shell needs optimization.
- Read-only physical inventory: two active links from running ALSA Audio/Source nodes to running Stream/Input/Audio nodes with non-monitor ports, no video4linux nodes. No recording or capture activation. Latest candidate files do not match installed configuration and native panel is not mapped on physical session. Controlled camera/microphone test remains pending.
- Added check-physical-desktop.py for read-only before/after boot ID, suspend clock delta, candidate source identity, native panel mapping and theme persistence checkpoints. Synthetic compare fixtures passed. Actual suspend/reboot not performed; candidate must be trialed or installed before qualifying physical persistence.
- BLOCKED: authorized signing key still absent. No authenticated distribution ISO, full Waybar replacement, or release publication. Host desktop process identities unchanged.
- PASS: complete source validation 192/192, zero failures (source-native-phase4.log).

## Native GhostShell phase 5

- PASS: new check-native-events.py cache expiry, invalidation and in-flight race fixtures, event classification, fragmented and concatenated JSON frames, incremental capture add/remove, missing port and malformed frame bounds. Existing state/service fixtures pass.
- PASS: nested-desktop-17 integration; nested-desktop-18 final full graphical regression including six themes, 50 sidebar cycles, compositor idle inhibition, tray/menu/media/notification fixtures, window focus/movement, virtual output hotplug, monitor-local event updates, five simulated resume events, preference restart and fallback.
- PASS: read-only host persistent PipeWire initial graph classification matches one-shot snapshot, and monitor thread shuts down cleanly. No capture activation.
- Benchmark: native-benchmark-2/benchmark.json (Haunt, nested compositor, private D-Bus, 8s warmup, one trial per mode/output count; measured before final graceful SIGTERM cleanup). Single-output Waybar CPU 0.099%, PSS 25.51 MiB, RSS 71.09 MiB, startup 0.187s; native CPU 0.594%, PSS 36.29 MiB, RSS 72.06 MiB, startup 0.501s (20.19s each). Dual-output Waybar CPU 0.264%, PSS 26.71 MiB, RSS 72.54 MiB, startup 0.348s; native CPU 0.528%, PSS 36.96 MiB, RSS 72.90 MiB, startup 0.518s (approximately 15.15s each). CPU includes reaped children; panel-only memory comparison excludes compositor and external services. No connected PipeWire worker survived sampling in private session; tree sampler subsequently extended to enumerate all threads for future measurements. Prior baseline was two trials per mode; short samples do not establish production performance. Startup target met; PSS and CPU targets not met.
- BLOCKED: authorized release signing key unavailable; physical desktop remains unchanged.
- PASS: complete source validation 193/193, zero failures (source-native-phase5.log).

## Native GhostShell phase 6

- FAIL then PASS: nested-desktop-19 initially missed tray initialization after lazy construction; fixed initial state delivery. nested-desktop-20 targeted Haunt input suite passed no secondary contents allocated at startup, first-use calendar/quick settings, reopen reuse, Tab/Escape, real pointer drag, tray/media/notification and idle fixtures, virtual monitor lifecycle, five simulated resumes, preference restart and fallback. This targeted input suite did not repeat the earlier six-theme/50-sidebar-cycle suite.
- PASS: native-state and native-events fixtures, managed profile and diff checks.
- Benchmark native-benchmark-3/benchmark.json: same Haunt nested desktop, private D-Bus, eight-second warmup; one short trial per mode/output count. Single-output Waybar CPU 0.148%, panel PSS 25.36 MiB, tree PSS 30.54 MiB, startup 0.187s; native CPU 0.346%, panel PSS 35.29 MiB, tree PSS 42.18 MiB, startup 0.503s (20.22s each). Dual-output Waybar CPU 0.198%, panel PSS 26.69 MiB, tree PSS 32.04 MiB, startup 0.345s; native CPU 0.527%, panel PSS 35.40 MiB, tree PSS 42.17 MiB, startup 0.347s (15.17s each). Panel memory measured before first popover use; no sustained physical desktop or connected PipeWire qualification. Short trials may miss longer reconciliation intervals.
- Physical inventory: saved mode classic, native not mapped, candidate files do not match installed session, no video nodes, two existing ALSA capture links observed. No capture, suspend, reboot or desktop changes performed.
- BLOCKED: authorized release key and signed package inputs unavailable.
- PASS: final source validation 193/193, zero failures (source-native-phase6.log).

## Native GhostShell phase 7

- PASS: idle lightweight sampling, explicit provider refresh and resume reset fixture, cache/capture fixture; source-only validation 193/193.
- PASS: nested-desktop-21 targeted Haunt suite: no secondary contents allocated at startup, first-use and reuse, keyboard Tab/Escape, actual drag-to-workspace, media/tray and notification, virtual hotplug, idle protocol, five simulated resume events, saved preference restart and native crash fallback. Full six-theme/50-sidebar test not repeated in targeted mode.
- PASS: read-only persistent PipeWire initial graph agrees with one-shot classification; wake pipe interrupts blocked selector and worker shutdown took approximately 0.003s. No recording or capture activation.
- PASS: native-benchmark-4/benchmark.json, private nested Hyprland, Haunt, 8s warmup, native-only 65.67s per output count. Single: 0.442% CPU, RSS 71.07 MiB, panel PSS 35.42 MiB, tree PSS 35.47 MiB, startup 0.507s. Dual: 0.426% CPU, RSS 71.23 MiB, panel PSS 35.54 MiB, tree PSS 35.61 MiB, startup 0.349s. Single end-of-trial smaps PSS categories: heap/anonymous 23.79 MiB, GTK rendering 2.05, Python/bindings 2.83, other mapped files 6.55, other 0.12. Neither memory target met; one trial each; private services and connected-helper workloads not representative of full physical desktop.
- PASS: python -B scripts/check-physical-preview.py --preview ~/ghost-release-audit/physical-preview-phase7. Real single physical output, nonexclusive surface 1342x40, Waybar unchanged, preview cleaned up. No installed configuration, interaction, device settings, suspend or reboot changed.
- BLOCKED: build preflight exit 1 (build-host-phase7.log), all four unsigned inputs verified but signed database and four detached package signatures absent. Authorized signer absent. No trust policy changes or ISO created.

## Native GhostShell phase 8

- PASS: final source-only validation 193/193, zero failures (source-native-phase8.log); targeted nested-desktop-22 input/resume regression, lazy controls, tray/media fixtures, actual window drag and drop, monitor hotplug and fallback. Trace mode keeps service snapshots enabled for regression. Hidden-menu service queries are deferred in regular mode.
- Prior local physical-takeover-phase8/result.json records actual temporary candidate takeover (1342x40), explicit fallback, persisted preference across supervisor restart, native termination fallback, and restoration of installed Waybar. Physical panel PSS 38.29 MiB and tree PSS 46.85 MiB, single measurement; not actual suspend, login or reboot. Current installed configuration remains classic.
- Prior exploratory benchmarks 5–7: PSS remained above 30 MiB; benchmark 7 single/dual PSS 35.19/35.38 MiB, CPU 0.198%/0.198%, 30-second private nested samples. Benchmark 6 PSS 48.11/48.31 MiB; unsuccessful memory experiment not retained. These prior trials are not a controlled comparison of the final tree.
- BLOCKED: build-host-phase8.log still requires authorized signer, signed database and four package signatures. No authenticated ISO.

## Compiled Rust GhostShell core (experimental)

- PASS: bash scripts/build-rust-shell.sh: locked offline Rust build, formatting check, two unit tests (monitor geometry/counts and safe theme tokens), Clippy with warnings denied, optimized binary generated. Rust 1.100.1, GTK 3.24.52, gtk-layer-shell 0.10.1, JSON-GLib 1.10.8. No third-party Cargo crates.
- PASS: rust-desktop-1 and rust-desktop-2 real nested Wayland runtime tests: 641x41 native surface, monitor-local initial and changed workspace state, real disposable window count/add/remove, second output addition/removal, theme refresh, clean termination and restored Waybar. Final build hardens GTK destroy handler lifetime and restricts exclusive mode to the disposable test harness.
- Benchmarks: first single/dual panel PSS 9.90/10.15 MiB; second single/dual 9.86/10.14 MiB, RSS 37.07/37.52 MiB, CPU 0.080%/0.040% of one core, tree PSS equal to panel PSS during samples. Final single request-to-map 0.166s, second output hotplug-to-map 0.346s (not dual cold startup). Five-second warmup, 25.06s per trial, private nested compositor, trace mode. No feature equivalence: core does not include resident Python tray, capture, media, notification, idle inhibition or full quick settings. No connected helper benchmark, physical native takeover, suspend or reboot of Rust build. Raw JSON in rust-desktop-1/benchmark.json and rust-desktop-2/benchmark.json.
- PASS: rust-physical-preview-1/result.json: actual Acer single output 1342x41 nonexclusive preview, original Waybar PID unchanged, clean preview cleanup.
- Previous Python phase-8 source-only suite 193/193. New Rust crate separately validated; full source suite not repeated after adding optional prototype harness.
- BLOCKED: authorized project signing key remains absent. Prototype not packaged or installed; Python/Waybar default and recovery unchanged.

## Rust service integration

- PASS: locked offline build, five unit tests (including CPU/memory, capture framing/partial graph, bounded controls), rustfmt and Clippy with warnings denied.
- PASS: host read-only --privacy-check reports existing Mic active. No recording initiated.
- PASS: rust-desktop-3 real nested Wayland: lazy popover construction, real GTK pointer click pauses isolated MPRIS fixture, reopening reuses widgets, workspace changes, window count, monitor hotplug/removal, theme and restored Waybar.
- Benchmark rust-desktop-3/benchmark.json: single-output pre-menu PSS 10.06 MiB, RSS 37.25 MiB, CPU 0.160%, startup 0.168s. Dual-output after menu use PSS 12.10 MiB, RSS 39.66 MiB, CPU 0.120%, hotplug 0.347s. 25-second samples, tree PSS equal to panel PSS during samples. Private session PipeWire unavailable; connected helper cost and physical controls not measured.
- LIMITATIONS: tray/DBusMenu, native notification history, idle inhibition, calendar, drag-and-drop and actual suspend/reboot remain unported/unverified. Media uses default player; action failure feedback and full provider qualification pending. Existing Python and Waybar modes unchanged.

## Rust tray, notification and calendar integration

- PASS: locked offline build, 8 Rust unit tests, formatting and Clippy with warnings denied.
- PASS: actual private D-Bus StatusNotifier registration, spoof rejection, deduplication, passive/active status updates and disconnect cleanup. Full DBusMenu, pixmap conversion and real application activation acceptance remain pending.
- Initial rust-desktop-main-1 passed tray, calendar and history but failed the media click after adding an outer scrolled popover. Changed to separate Controls/History/Tray tabs; rust-desktop-main-2 passed real media click, lazy calendar and menu reuse, notification history delivery, workspace counts, output hotplug/removal, theme refresh and restoration of Waybar. Private session service activation and cleanup warnings remain; no host desktop replacement.
- Final nested benchmarks (25.06 seconds each): single-output PSS 10.12 MiB, RSS 37.45 MiB, CPU 0.199%, startup 0.164 s; dual-output after menu use PSS 11.90 MiB, RSS 39.59 MiB, CPU 0.080%, hotplug 0.188 s. Tree PSS equal to panel PSS in samples. Not full parity or physical connected-device benchmark.
- PASS: source-only release validation 194/194, zero failures (source-rust-main-next.log). Hosted Rust validation workflow added; remote CI has not yet been run/verified.
- Physical Rust takeover, suspend/reboot, Wayland idle inhibition, native window drag, authenticated package signing and ISO build remain outstanding.

## Independent kernel DMA qualification

- Integrated the previously local scatter/gather DMA checkpoint and hardened static mapping preflight, DTE publication ordering, bus-master gating and command-ring handling.
- PASS: ASan/UBSan host DMA mapping plan and ring offsets fixture. CI step added; hosted execution pending.
- PASS: BIOS and UEFI, both initialization orders (4/4 complete cases), concurrent isolated NVMe/USB, 12 KiB PRP scatter read, USB dynamic buffers, bounded recovery, fault containment and unchanged disposable disk hashes. One UEFI pre-kernel timeout passed on a fresh retry.
- PASS: normal Multiboot2/linkage check and native, graphics and bare-metal ISO builds. Hardware-lab ISO SHA-256 19a627f474639c9d14e24adcbdd1dcbdce194941ca6481c11d1e36003e1b4e23. Full normal runtime matrix not repeated.
- Physical controller activation remains disabled. No distribution ISO or release signing claimed.

## IVRS topology and IOVA planning

- PASS: ASan/UBSan fixtures for full-width requester IDs, segment-aware multi-unit catalogs, chained aliases, range aliases, ambiguous routes, duplicate descriptors, IOVA fragmentation, alignment, boundary and overflow rejection. Two IVRS fuzz campaigns, 30,000 iterations each; second seeded with synthetic multi-controller data.
- PASS: offline read-only strict topology plan for four inventoried endpoints in the previously saved Acer firmware table. Not a fresh firmware capture or actual IOMMU activation.
- PASS: all four combined DMA laboratory runtime cases, disposable disk hashes unchanged; one UEFI pre-kernel timeout passed on fresh retry. Hardware-lab ISO SHA-256 afa7d6222260611e7b82f6a0911bfc0ec08c41dfdee4dff590c57f1c78be5909. Native/graphics/bare-metal build and Multiboot2/linkage checks passed.
- LIMITATIONS: host topology model only, live DMA scatter window remains 16 slots, larger window/extent planner not active, SMP gating unchanged. Physical NVMe/USB binding disabled, interrupt remapping and USB recovery pending. New hosted CI checks not yet verified.

## Expanded DMA window and strict runtime diagnostics

- PASS: 64-page lab allocator, 64 actual NVMe reads, exhaustion, duplicate high-index release rejection, stale handles and exact frame accounting in all four combined BIOS/UEFI cases. All four completed without a pre-kernel retry; historical intermittent firmware timeout is not considered resolved. Disposable disk hashes unchanged.
- PASS: BIOS and UEFI read-only diagnostic image with emulated AMD-Vi capability matches. Normal Multiboot2/linkage and native/graphics/bare-metal ISO builds passed. Hardware-lab ISO SHA-256 4c0dcdb7a0ae087ea3028df5fa17d6206c3023f3b9ccc23d3438b520f587b0e6.
- Current read-only Linux inventory: one IOMMU, four storage/USB endpoints in distinct Linux IOMMU groups. Not GhostOS physical hardware qualification. Single active lab controller, segment-zero diagnostic lookup, BSP-only mappings and physical activation restrictions preserved. Full normal runtime matrix not repeated.

## Controller context, contiguous IOVA and PCI synchronization

- PASS: independent controller alignment/state fixture, IOVA placement fixture, eight-thread spin guard stress (160,000 updates), ASan/UBSan.
- PASS: final combined DMA laboratory matrix 4/4, including aligned contiguous four-page extent reads, existing scatter/read, exhaustion and exact frame accounting tests; disposable disk hashes unchanged. No retries in final run.
- PASS: BIOS/UEFI read-only AMD-Vi diagnostic boots and normal Multiboot2/linkage/native/graphics/bare-metal builds. Lab ISO SHA-256 b8abee31d95899bc69531032cb0536e4a13d9c12736952c5ead9499915048a4c. Diagnostic ISO SHA-256 4ef8e8a66c24fda831c4c2adfb9d0247bd801454b59a7964acf66c9ab55c015a.
- LIMITATIONS: one instantiated controller, existing 64-page IOVA window and eight-page batch, no active alias routing, no full SMP DMA qualification or physical activation. Historical intermittent UEFI timeout not considered fixed. Hosted CI and full normal runtime matrix not verified in this phase.
