# GhostSecurity

The core security utility provides a local, read-only baseline audit. It is not
a vulnerability scanner or a guarantee of system security.

    bash tools/ghostctl security audit
    bash tools/ghostctl security json
    bash tools/ghostctl security packages

The audit checks selected kernel settings, maximum permissions on four
system paths, configured repository signature requirements (including global
policy when the repository has no explicit override), firewall/SSH service
state and local listening sockets. Partial explicit repository overrides
that cannot be interpreted confidently are reported as UNKNOWN. A PASS is
limited to that check. An inactive firewall service does not prove that no
packet-filter rules exist. The package command uses pacman -Qk to check
file presence for linux, systemd, pacman and ghostctl; it is not a
cryptographic content integrity check.

## Kernel hardening baseline

security/60-ghostos-hardening.conf is now synchronized into the candidate
ISO /etc/sysctl.d. It raises kernel.kptr_restrict to 1 and retains ASLR,
dmesg restrictions, protected links, FIFOs and regular files. Existing
installations are not modified automatically. Review all local overrides and debugger needs,
and test the effective settings in a disposable VM before deployment.
Do not blindly apply all sysctl files on a running production machine.

## Development baseline

The current laptop has ASLR=2, dmesg_restrict=1, ptrace_scope=1,
unprivileged_bpf_disabled=2, protected hardlinks/symlinks=1 and
kptr_restrict=0. All four inspected permissions meet the selected
baseline. SSH is masked and nftables.service is inactive. Core and extra
inherit the global package-required, trusted-only policy; database
signatures are optional. The future GhostOS repository must explicitly
require trusted package and database signatures.

No changes to network access, system permissions, sysctls, or firewall
configuration were made. A firewall ruleset must be designed and tested
for the actual network and application requirements (including IPv6,
DHCP, discovery, and remote access). Do not flush or replace an existing
ruleset remotely. Keep emergency access and test in disposable VMs.

Before release, run source validation and package verification, then test
signed package installation and security policy on a newly built BIOS
and UEFI VM. Review real firewall rules with authorized local privileges.

## Name resolution defaults (2026-12-09)

The managed candidate profile installs
/etc/systemd/resolved.conf.d/70-ghostos-resolver.conf with LLMNR=no.
Global disablement overrides per-link LLMNR enablement. Standard DNS
and the existing mDNS setting are unchanged. Environments depending on
LLMNR for single-label names may need DNS search domains or explicit
administrator configuration instead. See systemd resolved.conf(5).

On the development machine, systemd-resolved reported LLMNR=yes and
MulticastDNS=yes; wildcard TCP/UDP 5355 and UDP 5353 were observed.
Neither wildcard binds nor the inactive firewall units establish
external reachability. No running resolver, firewall, sysctl or
network connection was modified during this work.

On a newly built live and installed guest, check the effective global
LLMNR value, absence of resolver-owned port 5355 listeners, ordinary
DNS resolution, DHCP, mDNS where supported, and admin override
behavior. Static fixtures alone do not establish these results.
The existing kptr_restrict candidate and firewall design still
require reviewed privileged deployment.

## Luna service privilege reduction

All three user units retain NoNewPrivileges and use a private 0077
umask. LockPersonality restricts process execution-domain changes.
The two background units also restrict realtime scheduling. Their
private runtime directories remain mode 0700. RestrictSUIDSGID was
rejected: on the development host it caused Bubblewrap to fail opening
/usr with Function not implemented. Preserve sandbox functionality;
NoNewPrivileges continues to prevent privilege gain on execution.
These are defense-in-depth controls, not full isolation from the same
user account or a guarantee that all systemd sandbox features are
enforced on every host. No global user-namespace disablement, blanket
network restrictions, BPF changes or debugger policy changes. The
workspace keeps its existing reviewed action and Bubblewrap boundaries.

Validate actual user service startup, local backend startup, inference,
speech, notifications, sandbox tests and cancellation on the candidate.
The kernel defaults require boot testing and administrator review on
existing installations. No global sysctl changes on the development host.

## Automated security regression suite

    python scripts/check-security-suite.py
    python scripts/check-security-suite.py --require-sandbox

The runner executes a fixed set of thirteen checks under disposable HOME
and XDG directories, with a minimal environment, no inherited API
credentials, and per-check deadlines. It reports JSON outcomes on stdout
and progress on stderr. The suites cover kernel policy, audit visibility,
signature policy, vault encryption, restore tampering, diagnostic privacy,
privilege delegation, release evidence, dependency metadata, and all
Luna unit fixtures. The actual sandbox probe uses only generated fixture
code and the same production Bubblewrap command as Luna. It verifies
separate network/PID namespaces, read-only project access, absent
external fixture data, clean environment, temporary writes and zero
effective capabilities.

A missing or unusable sandbox is explicitly skipped in portable source
validation; --require-sandbox treats this as failure. A failed isolation
assertion after successful startup is always a failure. Tests never
fall back to unsandboxed execution. Source validation and GitHub CI invoke
the suite automatically. A report is not a signed runtime attestation,
a complete network-isolated test environment, a CVE audit, or evidence
that an installed ISO satisfies the release gates. No dependency names
are submitted to a vulnerability service by this runner. Review scripts
before running them on an untrusted checkout. Individual failing scripts
can be rerun directly to inspect fixture diagnostics.

## Installed workstation firewall

The candidate includes nftables and enables ghostos-firewall.service
in the installation target, not in the live installer. Default input
and forwarding drop; output allowed. Loopback, tracked replies, DHCP
client replies, ICMP/ICMPv6 and link-local multicast DNS are allowed.
No inbound TCP service ports are opened. Reload replaces only the
dedicated inet ghostos_host table; stopping the service removes only
that table. Other firewall tables remain untouched.

Container networking, VM forwarding, hotspots and inbound remote
administration require explicit administrator policy review. Existing
installations are not automatically enrolled. The security runner
checks syntax and actual policy loading/reloading/removal in a
disposable user/network namespace. --require-sandbox now requires
both runtime isolation checks. Two isolated namespaces connected by a veth pair also verify actual
IPv4 and IPv6 TCP/UDP inbound denial and outbound TCP with tracked
replies. This does not test DHCP, DNS, discovery or installed-guest
firewall behavior.
GhostShield lists the managed service without treating its active
state as proof of firewall effectiveness.

## Public toolkit advisory preflight (2026-12-09)

    python scripts/audit-webdev.py --online

This explicitly sends the public pinned GhostOS npm toolkit dependency
metadata to the public npm registry, using temporary manifest/lock
copies, a clean environment, separate empty npm config files and
disabled lifecycle scripts. It does not install packages, run
advisory fixes or examine private projects. A fresh toolkit installation
now requires a successful high/critical advisory preflight; an
unavailable or malformed report blocks setup. Exit 0 means no high
or critical findings in that response, 2 means blocked findings, and
1 means unavailable (CLI usage errors can also exit 2). Lower findings
still need review. Existing toolkit installations and package versions
are unchanged; this guard is not a substitute for auditing installed
tools or for an OS-wide vulnerability audit.

Initial online audit of the public lock (SHA-256
da2686a37f0a3bc928ec43f7636addaf96e4845ce64162dde8df90c0556ef3f1)
reported 37 affected package entries: 1 critical, 20 high, 15 moderate,
1 low. Most trace to Vercel's transitive dependencies; npm suggests a
potentially incompatible Vercel change. Do not blindly force fixes.
Seven lock entries declare installation scripts: five esbuild entries,
fsevents and pnpm. Their declaration is not evidence of malicious code;
the script implementations were not reviewed. They remain unexecuted
in the audit. Existing Vercel tooling should not process untrusted
inputs until the affected dependency tree is reviewed and remediated.
