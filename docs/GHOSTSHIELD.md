# GhostShield

Phase 02: on-demand local security review. Launch with Ctrl+Alt+S,
ghost-shield, the shield icon in GhostPresence's control panel, or the
shield in Waybar's logo hover drawer.

- Overview: counts of selected PASS, REVIEW and UNKNOWN audit checks.
- Checks: existing ghost-security backend (kernel settings, sensitive
  file ownership/modes, package signature policies).
- Services: nftables, firewalld, UFW and SSH systemd unit states.
- Sockets: local TCP listeners and bound UDP sockets, classified by
  loopback, wildcard or non-loopback bind. No remote reachability tests.
- Auth: visible authentication-related journal records from a bounded
  24-hour query (up to 250 records from selected authentication processes).
  Displays time, source and event category, not raw messages or identities.

Firewall rules are inspected only if permitted by the current user.
An active service or a visible input chain does not prove protection.
Unknown firewall visibility is not equivalent to firewall disabled.
No matching auth records does not establish that there were no failures:
journal access may be incomplete, and the matcher is not exhaustive.
The review is not a vulnerability scan or a comprehensive security rating.

No changes to firewall, SSH, permissions, sysctl or package settings.
No root escalation, network scanning, background service, log retention
or automatic refresh. Refresh explicitly while the window is open.
The GTK3 dependency is already provided for GhostEye.

Run ghost-shield --check for a local health summary without raw logs.
Run python scripts/check-ghost-shield.py for fixture validation.
The existing ghost-security CLI is shipped by ghostctl; on development
checkouts GhostShield uses the adjacent copy of that read-only utility.

## Resolver hardening check

GhostShield now queries the running systemd-resolved manager over the
local system bus, without starting the service. Globally disabled LLMNR
passes this selected check; enabled or resolve-only requires review.
Missing service, inaccessible property and unknown responses are
UNKNOWN. This is not a test of remote reachability, DNSSEC or mDNS.
The --check summary distinguishes backend availability from individual
checks; adding an independent resolver result does not mask a missing
core audit backend.
