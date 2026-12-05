# GhostEye

Phase 01 of the GhostOS security desktop. A single-instance GTK3 network
dashboard, independent of the desktop shell. Run ghost-eye or press
Ctrl+Alt+E. In GhostPresence, hover over the right control island and click
the network icon. In Waybar, middle-click the network icon. Existing
network configuration controls remain available (GhostEye also links to
NetworkManager settings).

## Data and scope

- Selected interface RX/TX byte rates calculated from Linux sysfs counters
  and monotonic time, with a bounded two-minute graph. The default interface
  is taken from the default route where available. Loopback, VPN and other
  interfaces may be selected explicitly. Rates include interface traffic,
  not a speed test or a measurement of internet-only throughput.
- TCP and UDP socket snapshots using ss, with text search and filters for
  established TCP, listening TCP and bound UDP sockets. UDP UNCONN is
  not evidence that a service is reachable from the network.
- Process socket counts using visible owner metadata. Shared sockets can
  count for multiple process names. Restricted process owners are unknown;
  no per-process bandwidth estimate is fabricated.
- Interface address and link-state information from ip, and the configured
  resolver addresses from resolv.conf (which may point to a local stub).

No packet payloads, DNS queries, history logs, external lookups, scans, or
privileged commands are used. A worker samples only while the GUI is open,
with a two-second refresh and bounded subprocess timeouts. Data and graphs
are retained only in memory. Closing the window ends monitoring. UI remains
responsive during collection.

## Checks

Run python scripts/check-ghost-eye.py for offline fixtures and
ghost-eye --check for an address-free live collector health check.
GTK and Cairo packages are explicit ISO dependencies. The existing
GhostPresence/Waybar mode switch and boot artwork remain unchanged.
