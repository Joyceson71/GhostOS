# GhostOS 0.6.0-alpha qualification — 2026-12-16

**BLOCKED — do not publish.** Main and origin/main both resolve to a6e08636da74aa6236231a9d6bf6d122627ee530. The working tree contained pre-existing local changes, preserved during qualification. All changes in main working directory remain local and uncommitted; a separate local review snapshot may be used for a clean signing handoff. No tags, pushes, merges, issues, releases or uploads were performed.

## Release gates

| Gate | Status | Evidence / remaining action |
| --- | --- | --- |
| Source validation | PASS | Latest complete recorded run: 193 passed, zero failed (source-native-phase8.log). |
| Six canonical themes, exact order, forward/reverse shortcuts | PASS (fixtures) | Ten complete forward cycles and reverse cycle in fixtures; six live switches in isolated nested Linux session. |
| Original wallpapers | PASS | Six original 1920x1080 PNG checksums; five historic blobs match 2562cb78. Full-resolution rendering path retained. |
| GhostProfiles migration | PASS (fixtures) | Legacy data store retained; reversible retirement of obsolete executable overrides and exact old binding. Installed-package upgrade and legacy system launcher retirement still need verification. |
| Theme rollback | PASS (fixtures) | Staged generation, individual atomic replacements and rollback on injected failure; not a journaled multi-file transaction across power loss. |
| Waybar supervision | PASS (fixtures) | Singleton, restart and fallback verified in isolated nested Linux session; actual candidate desktop not booted. |
| Native Linux GhostShell | EXPERIMENTAL | Actual nested native takeover, restart/fallback, virtual monitor add/remove, monitor-local workspace updates, asynchronous telemetry, running-window indicators, tray lifecycle/pixmap fixtures, GTK DBusMenu remote action fixture, MPRIS, notification delivery, actual workspace movement backend and saved native preference verified. PipeWire capture classification, power controls and logind idle lease are implemented with bounded tests; physical device qualification remains pending. Compositor idle inhibition/release, virtual-pointer window dragging, Tab and Escape verified in nested Wayland. Comparative idle measurements show higher native CPU and PSS; optimization and physical acceptance still required. Five simulated logind wake events pass; actual physical suspend/reboot remains pending. Waybar remains default; full graphical parity, physical monitor and keyboard/accessibility acceptance pending. |
| Independent kernel | PASS (QEMU subset) | 10 functional cases, 12 defensive boot/fault cases, 1 disposable-image installation/upgrade/rollback case. Separate kernel version 0.0.41, not the Arch-based release. |
| Full validation | FAIL | 192 passed, six failed: repository signature, local repository inventory and four package signatures. |
| Distribution ISO | BLOCKED | build-iso.sh exits 1 at authenticated-input preflight; no candidate ISO produced. |
| Distribution BIOS/UEFI live, SDDM, desktop, Calamares install, reboot/recovery | BLOCKED | Need the exact authenticated candidate ISO. |
| Split reconstruction and metadata | PASS (fixture only) | Strict ordered parts, checksums and reconstruction; no candidate parts or signing. |
| Physical hardware | UNTESTED (candidate) | Earlier independent bare-metal core boot operator-confirmed; current installed Linux hardware inventory is not candidate driver qualification. |
| Publish | BLOCKED | All mandatory acceptance gates and explicit approval required. |

## Authenticated build dependencies

The existing unsigned Calamares 3.4.2-2, ghostctl 0.6.0-1, ghostos-memory 0.1.0-1 and linux-ghostos 7.3.7.arch1-1.1 package bytes passed consistency checks. Missing: the signed local database (ghostos.db.tar.gz and detached signature, plus required repository aliases) and detached signatures for all four package archives. Restore authenticated inputs through the established signing handoff in RELEASING.md; do not relax signature policy. Authorized key availability check failed on this host; no signing was attempted. Review/commit the source changes before running the clean-tree build gate.

Latest published release v0.5.1-alpha contains two ISO parts (1,992,294,400 and 320,159,744 bytes), SHA256SUMS, SHA256PARTS, both detached signatures, instructions and public key. Asset inventory checked only, not historical ISO reconstruction.

No v0.6.0-alpha ISO, size, digest, split parts, signed metadata, or release evidence exists yet. Candidate-specific release evidence must remain pending until real tests complete. See TEST_RESULTS.md for independent artifacts and actual commands.

### Phase 5 performance gate

Nested single-output native idle CPU 0.594% of one core (previous 2.058%, approximately 71% lower); PSS 36.29 MiB (previous 35.81 MiB), startup request-to-map 0.501 s. Two-output native CPU 0.528%, PSS 36.96 MiB, startup 0.518 s. Startup target met in these trials; CPU <0.5% and PSS <30 MiB targets not met. Waybar still more efficient. No physical candidate qualification; private session lacked working PipeWire/audio services, so connected-helper resource cost remains unmeasured. Keep native opt-in and release blocked.

### Phase 6 performance gate

Lazy GTK construction passed targeted graphical tests. Nested startup-before-use single-output CPU 0.346%, PSS 35.29 MiB; dual-output CPU 0.527%, PSS 35.40 MiB. Single-output CPU target met in this short trial; dual-output CPU and both memory targets not met. Whole panel process tree PSS 42.18/42.17 MiB. Waybar remains default. No physical candidate acceptance or authenticated ISO.

### Phase 7 performance and physical preview gate

Native nested single-output CPU 0.442%, PSS 35.42 MiB, startup 0.507s; dual-output CPU 0.426%, PSS 35.54 MiB, startup 0.349s, each 65.67s after 8s warmup. Both CPU targets met in these limited trials; PSS target failed. No concurrent Waybar benchmark for this phase; prior short samples are historical comparisons only. Connected PipeWire workload not qualified. Physical nonexclusive preview passed, but installed native takeover and physical suspend/reboot remain untested. Build preflight still rejects missing signed database and four package signatures; authorized signer unavailable. No distribution ISO.

### Phase 8 gate

Prior temporary physical native takeover, preference restoration after supervisor restart, explicit and termination fallback passed. Installed Waybar restored. Actual suspend/reboot remains unqualified. Python PSS target remains open. Authenticated inputs missing.

### Experimental compiled Rust core

Rust prototype nested core PSS 9.86/10.14 MiB (one/two outputs), CPU 0.080/0.040%, startup 0.166s for single output. Physical preview passed. These are not full feature-equivalent measurements; the Python full-shell PSS gate remains open. Do not switch production default or publish the prototype. Physical suspend/reboot and authenticated release remain blocked/pending.
