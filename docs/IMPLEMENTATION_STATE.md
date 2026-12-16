# GhostOS 0.6.0-alpha implementation state — 2026-12-16

This is local source qualification, not an installed-system upgrade. Existing uncommitted work was preserved.

## Desktop
- PASS (source/fixtures): Haunt, Spectre Core, Holy Darkness, Luna Drift, Corpsefield, Celestial Phantom in exact order. Ctrl+Alt+W advances, Ctrl+Alt+Shift+W reverses; Super+Alt+T selects. Ten complete six-theme forward cycles and reverse cycle passed.
- PASS (fixtures): GhostProfiles replaces old command, launcher and binding, retains rituals.json storage; migration backups/rollback and exact legacy binding replacement. Existing system-installed legacy launcher retirement and package upgrade remain untested.
- PASS: all six original wallpaper SHA-256 hashes and five restored historic blobs. Renderer uses original path without display-sized transcoding; serializes rendering with a runtime lock. Thumbnails remain a separate explicit cache. Login restoration path exists; actual reboot/resume and multi-monitor testing pending.
- PASS (fixtures): theme-transaction.py stages generated files, validates JSON/Lua, checks concurrent edits, publishes individual files atomically with active-theme marker last, and rolls back on failure. Symlink refusal and injected failure pass. This does not guarantee a multi-file atomic commit after SIGKILL or power loss.
- PASS (fixtures and isolated graphical session): GhostShell supervisor prevents duplicate ownership, restarts Waybar, supports explicit native trial/restart and fallback on native child termination. Session-aware process lookup checks runtime directory and display; pidfd-backed signals prevent cross-session process retirement. Waybar remains default. Temperature module added at 30-second interval.
- EXPERIMENTAL: native GTK panel now fits 665px nested output (641x40, previously overflowing at 1284x52). Compact launcher/window controls, calendar popover, ten workspace controls, quick settings and per-monitor panel lifecycle implemented. Real nested add/remove of HEADLESS-1 passed. Focused workspace is still global rather than monitor-specific; live telemetry, detailed running-app indicators, popup interaction, keyboard navigation and production parity need further work.
- PASS (nested Linux, not candidate ISO): actual ghost-theme switching and original wallpaper display on six themes; 50 sidebar IPC reveal/hide cycles with mapped/unmapped surfaces, supervisor restart, native takeover/fallback and virtual monitor hotplug. Actual pointer hover, physical displays, reboot persistence, five suspend/resume cycles and complete installed desktop acceptance remain UNTESTED. See TEST_RESULTS.md.

## Build and release
- Candidate metadata and documentation set to proposed 0.6.0-alpha. Obsidian distribution branding retained.
- Public CI adds sanitizer-backed IOMMU parser fuzz checks with failure propagation. Manual dedicated self-hosted workflows defined for independent KVM testing and signed-input distribution build/provenance; workflow syntax checked locally, hosted execution not exercised. Distribution GUI/installer testing still requires separate candidate-specific execution.
- Strict split reconstruction helper and tamper fixtures; BUILD-INFO.json and RELEASE-NOTES.md included in signed metadata staging. No actual signing or release assets created.
- BLOCKED: missing signed package repository and four detached package signatures. Existing clean-tree and trust checks retained.
- Independent kernel source unchanged in this qualification. Previous independent development version 0.0.41 compiled; 23 QEMU test cases passed. Original physical core boot remains operator-confirmed, not full device qualification.
- No installed configuration, primary bootloader, partitions, USB or firmware modified. No GitHub changes made.
