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

## Optional hardening candidate

security/60-ghostos-hardening.conf is a reviewed source template, not
an automatically installed sysctl policy. The candidate raises
kernel.kptr_restrict to 1 and retains existing ASLR, dmesg restrictions and
protected link settings. Review all local overrides and debugger needs,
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
