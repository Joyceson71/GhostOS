# GhostOS distribution transition

## Acceptance order

1. Restore access to the authorized signer, or perform a separately authorized
   key rotation with a verified trust transition. Sign all four ISO packages
   and repository metadata per RELEASING.md. Verify on the builder.
2. Run check-build-host.sh --build and build a new versioned ISO using the
   documented release process. Record exact package inventory and source commit.
3. Test both kernels in disposable BIOS/UEFI installed-system guests. Verify
   normal and recovery initramfs, GRUB entries, desktop, network, update trust,
   and independent stock-kernel recovery. Complete the candidate-bound report.
4. Install the signed kernel in parallel on the physical host with a verified
   backup and stock recovery. Manually boot the candidate first, check actual
   hardware, power management and security. Promote its GRUB entry only after
   passing acceptance; retain the stock kernel. Do not change the default
   merely because an image boots in QEMU.
5. Gradually own the distribution infrastructure without renaming or forking
   shared components solely for branding.

## Offline baseline (2026-12-10)

`python3 -B scripts/ghostos-distribution-audit.py` found 1,081 installed
packages, including 1,079 names and exact versions in the cached Arch
core/extra databases, one GhostOS-owned package name, and one name absent
from those caches. No configured cache was unavailable. These counts do not
establish package origin, signature validity or upstream freshness. The host
still runs 7.3.7-arch1-1. GhostKernel is built and integrated into ISO source,
not installed. Use --details for a private local inventory; do not publish
host inventories unnecessarily.

## Infrastructure ownership roadmap

| Layer | Current | Next acceptance milestone |
| --- | --- | --- |
| Identity and desktop | GhostOS configuration and shell | Package every maintained system component with ownership and upgrade tests |
| Kernel | GhostKernel candidate, stock host | Signed installation and recovery acceptance |
| Signing | Pinned project public key; signer unavailable | Verified signer or separately authorized trust rotation |
| Package manager | pacman/libalpm | Keep compatible; build GhostOS policy and tested transaction frontend |
| Repositories | Arch core/extra, local unsigned GhostOS inputs | Signed GhostOS package/update repository with verified client configuration |
| Build infrastructure | Arch packaging and archiso | Isolated reproducible build workers, pinned inputs, signed provenance and tested installer |
| Base userspace | Arch-packaged glibc/systemd/toolchain | Maintain upstream updates and licenses; evaluate staged rebuilds in isolated guests |
| Security updates | Upstream Arch advisory and package ecosystem | Track upstream CVEs, rebuild and sign tested fixes; establish update SLA and rollback |

First establish a reliable signed GhostOS repository. Retain upstream
repositories for dependencies until a complete, maintained replacement
closure is verified. Never disable them on the running system to create
an appearance of independence. A full independent distribution requires
continuous packaging, security maintenance, dependency resolution, mirror
availability and recovery testing; it is not a single kernel or branding
change. GPL and other upstream license obligations remain applicable.
