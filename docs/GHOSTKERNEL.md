# GhostKernel: experimental 250 Hz profile

Status: authenticated recipe and upstream source verification; offline configuration checks. Not a
compiled, signed, boot-tested or production-ready kernel. GhostOS continues
to use the distribution-supported Arch kernel by default.

## Design

The first candidate is based on the exact Arch Linux package revision
7.3.7.arch1-1, commit 6e2a8d17ec6ea57eee1e0e8b239b9a49d5d0da38, which matches
the development machine's running kernel. This is an experimental baseline,
not a claim that this is the latest security release. Rebase to a supported
patched release before distribution. Upstream recipe and configuration
SHA-256 digests are pinned in scripts/ghostkernel-profile.py. The original
upstream kernel and patch source checksums and valid PGP fingerprints remain
in the generated recipe.

The derived package is linux-ghostos 7.3.7.arch1-1.1. Its kernel release must
end in -ghostos and its package must not replace the upstream linux package.
The only intended kernel configuration change is HZ_250 (250 Hz). Dynamic
preemption, tickless operation, high-resolution timers, BTF, Rust support,
module signing, security mitigations and broad driver compatibility are
retained. Do not use localmodconfig or disable security features to reduce
build size. A lower tick rate may reduce some periodic overhead but does not
imply a fourfold CPU, RAM or power reduction. Benchmark against stock.

Only the experimental kernel/modules are packaged in this initial stage;
headers and docs are omitted. Out-of-tree modules (including DKMS NVIDIA
drivers) are not supported by this candidate. Do not install on systems
that require them.

## Prepare

Run as a regular user on an Arch x86_64 build host:

    bash scripts/ghostkernel.sh preflight
    bash scripts/ghostkernel.sh prepare

Preparation fetches the exact upstream packaging tag, verifies the annotated tag object and maintainer signature using the
installed Arch public keyring, the commit and pinned input digests, transforms the recipe, and generates .SRCINFO.
No kernel source is compiled or installed by preparation. Tag verification
is distinct from source tarball/patch signature verification, which is
still required before building. The printed
staging directory is under work/ghostkernel and ignored by Git.

Review the generated recipe, original configuration and upstream signing
fingerprints. Verify the source separately, without build dependencies:

    bash scripts/ghostkernel.sh verify-source /absolute/path/to/prepared/stage

The helper reauthenticates the tag and checks the exact public key files
against the authenticated commit and expected fingerprints. Both verification
and build use stage-local sources and a temporary keyring. Source-key trust
is delegated to the authenticated Arch packaging commit. Source signatures
and checksums remain mandatory, including at build time. Build on a disposable or dedicated machine with
adequate RAM, disk and swap. As observed on 2026-12-10, the development laptop lacks pahole,
rust, rust-bindgen and rust-src. QEMU is installed, 3.5 GiB swap is
available and roughly 202 GiB disk space is free. Install missing
packages through a reviewed full Arch upgrade locally, then rerun
preflight. Remote administrative commands are blocked.

## Build (only after prerequisites and source trust are established)

    bash scripts/ghostkernel.sh build /absolute/path/to/prepared/stage

The script checks the matching clean checkout and pinned inputs, builds
at low priority with two compile jobs and never installs packages. Build
outputs are unsigned development artifacts. Use the existing authorized
release signing machine for any later distribution; do not put secrets
in this repository or CI.

## Required test gates before installation or release

1. Confirm actual Kconfig resolution and the configuration difference.
   The recipe refuses changes to protected hardware/security symbols.
2. Inspect the finished package metadata and module tree. Ensure
   linux-ghostos uses its own release directory and package base, does not
   replace linux, and does not contain other package-owned files.
3. Install only a verified signed candidate in a disposable GhostOS VM,
   retaining stock linux. Check initramfs generation and distinct GRUB
   menu entries. Test stock and experimental boots, BIOS and UEFI.
4. Verify uname -r, modules, networking, storage, graphics, sleep and ZRAM.
   Run representative tests on supported hardware only after VM success.
5. Compare repeated stock/candidate boot, idle power, responsiveness and
   workload tests under identical settings; record measurements.
6. Demonstrate recovery by booting the original kernel and removing the
   experimental package. No production default change before successful
   recovery tests.

This phase does not enroll a kernel repository, alter bootloader settings,
modify the running kernel, or install dependencies. Any package release
requires the normal signing and runtime validation gates.

## Initramfs comparison

Use the independent [initramfs lab](INITRAMFS.md) to compare compression profiles without replacing the installed kernel or boot images. These archive checks complement, but do not replace, the kernel boot test gates.

## Source verification milestone (2026-12-10)

The authenticated 7.3.7 recipe downloaded the 155 MiB Linux tarball and
the Arch patch. makepkg verified both source signatures, SHA-256 and
BLAKE2 checksums, and the base configuration. No source compilation or
kernel installation occurred. Kconfig resolution and package output
remain unverified; pahole, rust, rust-bindgen and rust-src are missing.

## Local package and virtual-boot smoke test (2026-12-10)

After the build exits successfully, run from the repository root:

    python3 -B scripts/ghostkernel-verify-boot.py /absolute/path/to/linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst

Requires Python 3.14 with zstd tar support, zstd, modinfo, GCC with static
libc, cpio, QEMU and access to /dev/kvm. The version-pinned verifier checks
archive paths and member types, metadata, expected module-release tree,
one module's vermagic, compressed-stream integrity and SHA-256 stability.
It extracts only the kernel image and one module into a private temporary
directory. It boots that image with a minimal static initramfs and checks
the guest's uname release marker and exit status. No host disks, network
devices, host kernel installation or bootloader changes are involved.

The cached stock Arch 7.3.7 package passed the control (6,575 modules),
including a QEMU boot of its extracted kernel image. Reproduce with:

    python3 -B scripts/ghostkernel-verify-boot.py --stock-control /var/cache/pacman/pkg/linux-7.3.7.arch1-1-x86_64.pkg.tar.zst
    python3 -B scripts/check-ghostkernel-package.py

The development build is still active, using source commit
22f2e9058f535d6b156de7388d61c5913738e057. Its resolved config passed all 51
protected-symbol checks; the only three changed entries were HZ, HZ_1000,
and HZ_250. No candidate package or candidate boot result exists as of
this check. The new verification-only commit does not modify the running
build recipe. Do not attempt to reuse the old staging directory for a
new build under a different checkout revision.

Limitations: this is a local smoke test, not package signature verification,
full module auditing, proof of provenance, performance validation, or
BIOS/UEFI installed-system recovery testing. Only test trusted, finished
development artifacts. Release gates remain mandatory.

### Inventory and build metadata gate

The verifier additionally compares every normalized packaged module path
with the complete modules.order list, rejects duplicate module identities,
checks .BUILDINFO package identity and pins the expected GhostKernel
PKGBUILD SHA-256 (8e2aff7f9961c46216c59613ac2470eb617d75badde4bfea8949f243617a4bbe).
These are consistency checks, not a cryptographic package signature or
proof that the declared build recipe was actually used.

### Signed module guest test

The development smoke test now extracts the signed, dependency-free
loop block module in addition to the sample module and kernel image.
It checks loop vermagic and signer metadata, decompresses the bounded
module for the initramfs, boots with module.sig_enforce=1, checks the
actual guest sysfs signature-enforcement flag, and loads loop using
finit_module. A successful guest marker requires the module to load
under signature enforcement. This exercises one signed module, not the
full module set or package signature. The stock Arch package is the
positive control; the GhostKernel candidate still requires this test.
The malformed package and inventory fixtures also run in a separate
Python 3.14 CI job, without KVM or privileged operations.

### First GhostKernel image boot (2026-12-10)

The active build from source commit 22f2e9058f535d6b156de7388d61c5913738e057
produced a 17 MiB x86 bzImage. Its private snapshot matched the source
image SHA-256 before and after testing:

    6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f

Resolved configuration SHA-256:

    929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035

The QEMU/KVM direct-kernel smoke test (one vCPU, 512 MiB, no disk or NIC,
minimal static initramfs) reached userspace and powered down normally:

    GHOSTKERNEL_BOOT_OK release=7.3.7-arch1-1.1-ghostos

All 51 protected configuration checks passed. This is an intermediate
image boot, not a completed package test: module compilation/linking
and package creation were still active. No signed-module guest test,
package integrity test, installed-system test or benchmark has yet
passed on the GhostKernel candidate. The host still uses stock Arch
Linux. The candidate must pass the full package and signed-module
smoke test after successful build completion.

## Transition to GhostKernel as primary kernel

Do not remove the Arch kernel or replace its module files. The candidate
package is parallel-installable; the installed mkinitcpio hook recognizes
its pkgbase and generates separate /boot/vmlinuz-linux-ghostos and
/boot/initramfs-linux-ghostos.img paths. The current hook template enables
the default initramfs only; a separate fallback initramfs must be
explicitly configured if desired. Retain the stock kernel and its
existing fallback initramfs.

The current default is GRUB_DEFAULT=0; menu ordering must not be assumed
to select GhostKernel safely. The host GRUB generator supports
GRUB_TOP_LEVEL, but only change the default after a signed candidate has
passed package inspection, signed-module boot, guest installation,
bootloader and rollback testing. First boot GhostKernel manually and
verify the running release and actual hardware. Keep the stock entry
available and verify that it boots. Do not remove stock Linux merely to
change branding.

Read-only readiness audit (no root required):

    python3 -B scripts/ghostkernel-transition.py

The report checks installed package identities, unique module-release
directories, separate kernel image digests, literal default initramfs
presets and image release inspection. GRUB syntax and kernel path
references are inspected only when readable; the report deliberately
does not attest menu entry correctness or runtime bootability. Root-only
files can produce UNKNOWN. This is not a deployment authorization gate.

The experimental image is a Linux derivative, not an independent kernel.
Changing the default does not replace Arch userland, repositories or
package manager. Those are separate projects. The installer and ISO
continue to use stock Linux until the candidate is signed and tested.

### Mandatory signed/unsigned module distinction

The QEMU smoke test now also removes the signature trailer from a disposable
copy of the same loop module. With the actual guest signature-enforcement
flag enabled, the guest must reject this unsigned fixture with EKEYREJECTED
before accepting the original signed module. The stock Arch 7.3.7 control
passed both tests. The candidate is still compiling.

For a candidate that has been signed on the authorized project signing
machine, repeat the complete smoke test with:

    python3 -B scripts/ghostkernel-verify-boot.py --require-project-signature /absolute/path/to/linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst

This option requires a regular detached .sig file next to the package,
verifies it with the pinned GhostOS public release key and requires the
authorized primary fingerprint. It does not sign anything, install a
package or change GRUB. The unsigned development path cannot establish
deployment readiness. Positive project-signature validation remains
blocked until the authorized signing key is available; malformed and
missing signatures are rejected by fixtures.

## Paired QEMU benchmark (preliminary, 2026-12-10)

The benchmark helper compares two known kernel images with identical KVM
settings, a minimal static initramfs, one vCPU, 512 MiB RAM, no disk or NIC,
and 200,000 getpid system calls in each guest. It checks the reported kernel
release and alternates run order, preserves per-run measurements and records
image and initramfs SHA-256 digests. It refuses a running makepkg process
by default. The explicit --exploratory option permits noisy development
measurements only.

Three paired runs of stock 7.3.7 and the intermediate GhostKernel image
completed during active compilation. Median QEMU process wall times:
567.131 ms stock, 576.602 ms GhostKernel. Median guest syscall durations:
79.665 ns stock, 79.397 ns GhostKernel. These measurements do not establish
a performance gain or regression. Full OS boot, power, latency and real
application performance remain untested. Repeat against the verified final
package on a quiet host, using at least five paired runs:

    python3 -B scripts/ghostkernel-benchmark.py --stock /path/to/stock/vmlinuz --ghost /path/to/verified/ghostkernel/vmlinuz --rounds 5

The intermediate image is not the final packaged artifact. No installation
or host boot changes were made.

### Direct BIOS and UEFI image smoke test (2026-12-10)

The intermediate GhostKernel image with SHA-256
6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f
booted in QEMU q35 with KVM, one vCPU and 512 MiB under both default
legacy BIOS and OVMF UEFI firmware. The guest mounted sysfs, verified
the running release and checked the presence of /sys/firmware/efi:

    GHOST_FIRMWARE release=7.3.7-arch1-1.1-ghostos mode=BIOS
    GHOST_FIRMWARE release=7.3.7-arch1-1.1-ghostos mode=UEFI

Repeat with a trusted candidate image:

    bash scripts/ghostkernel-firmware-smoke.sh /path/to/bzImage

This uses a private temporary directory and private UEFI variable store.
No installed disk or network is attached. This is not a GRUB boot,
Secure Boot, installed-system or recovery test. The finished package and
authorized signing key remain pending.

### GRUB optical-media dual-kernel test (2026-12-10)

Two disposable GRUB optical images contained both kernel entries, with
the default set to GhostKernel in one image and stock Linux in the other.
Each image booted under legacy BIOS and OVMF UEFI via QEMU/KVM. All four
guests reported the expected kernel release and actual firmware mode:

    GHOST_FIRMWARE release=7.3.7-arch1-1.1-ghostos mode=BIOS
    GHOST_FIRMWARE release=7.3.7-arch1-1.1-ghostos mode=UEFI
    GHOST_FIRMWARE release=7.3.7-arch1-1 mode=BIOS
    GHOST_FIRMWARE release=7.3.7-arch1-1 mode=UEFI

Kernel image SHA-256 digests match the earlier paired benchmark.
Reproduce with:

    bash scripts/ghostkernel-grub-smoke.sh /path/to/ghostkernel/bzImage /path/to/stock/vmlinuz

The test validates the generated GRUB configuration and both menu
defaults through actual GRUB boot, not direct QEMU kernel loading.
It does not exercise interactive menu selection, an installed disk,
normal mkinitcpio root discovery, Secure Boot or the final package.
No host bootloader changes were made.

### Virtual ext4 root filesystem boot (2026-12-10)

The intermediate GhostKernel and stock Arch kernel both booted through
GRUB optical media and mounted a disposable 64 MiB ext4 virtio block
device directly as the read-only root filesystem. A static init verified
the root marker, ext4 filesystem type, read-only mount and actual firmware
mode, then powered off. All four boots (two kernels, BIOS and UEFI) passed.
The virtual disk SHA-256 was unchanged. Reproduce with:

    bash scripts/ghostkernel-root-smoke.sh /path/to/ghostkernel/bzImage /path/to/stock/vmlinuz

This exercises the built-in virtio and ext4 drivers, root mounting and
userspace from a block device. No initramfs is used. The virtual filesystem
is intentionally unpartitioned; GPT/PARTUUID discovery, normal mkinitcpio,
full GhostOS installation, installed GRUB, Secure Boot and real hardware
are not validated. No host disks were attached or modified.

### GPT partition and PARTUUID root discovery (2026-12-10)

The virtual root smoke test now accepts --gpt. It creates a regular scratch
image with a GPT partition at sector 2048, copies the fixture ext4 filesystem
into the partition, verifies the table and boots with root=PARTUUID rather
than a device name. The virtual disk is read-only in QEMU.

All four GRUB boots passed (intermediate GhostKernel and stock Linux,
each under BIOS and UEFI). Both image hashes matched earlier evidence;
the GPT virtual disk digest was unchanged after testing. Reproduce with:

    bash scripts/ghostkernel-root-smoke.sh --gpt /path/to/ghostkernel/bzImage /path/to/stock/vmlinuz

This tests GPT discovery and read-only ext4 root mounting with built-in
drivers. It does not test an installed GRUB disk, full GhostOS userspace,
normal mkinitcpio, Secure Boot or the final signed package. The build had
linked 6,575 modules and was in the packaging stage. Host boot settings
remain unchanged.

## Completed development candidate (2026-12-10)

The native unsigned package completed at approximately 14:51 IST:
linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst (152 MiB).
Build source commit: 22f2e9058f535d6b156de7388d61c5913738e057.

Package SHA-256:

    86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8

The packaged image SHA-256 matches the previously tested intermediate
image: 6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f.
Full module inventory (6,575), recipe hash, metadata, compressed stream,
sample vermagic and package digest stability all passed. With signature
enforcement verified active in QEMU, the guest rejected the unsigned loop
fixture and loaded the original signed loop module, then powered down.

The image extracted from the final package passed direct BIOS and UEFI
tests and four GRUB/ext4 virtual root boots (candidate and stock recovery
under both firmware modes). The same image hash was previously tested
with GPT/PARTUUID; that partitioned test was not repeated in this run.

Five paired benchmark rounds with no makepkg active at start or end:
median VM wall time 496.810 ms stock vs 495.318 ms GhostKernel; median
getpid syscall time 73.690 ns stock vs 72.537 ns GhostKernel. These
limited measurements are broadly comparable, not proof of a general
performance improvement. Per-run measurements are retained in the
candidate benchmark evidence JSON.

The package is unsigned, not deployed, and not a release. The authorized
project signing key remains unavailable. Do not weaken pacman signature
policy or install the candidate on real hardware yet. Signed package
verification, full installed-system tests, actual hardware testing,
recovery validation and the primary-kernel transition remain required.

## Candidate mkinitcpio and switch-root validation (2026-12-10)

Using the verified final unsigned package (SHA-256
86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8),
the module tree was extracted into a private scratch directory. depmod
generated dependency files for 7.3.7-arch1-1.1-ghostos in that directory.
With the tracked GhostOS stock mkinitcpio configuration, the normal
initramfs was generated without modifying /boot or installed modules:

    depmod -b "$scratch/root" 7.3.7-arch1-1.1-ghostos
    mkinitcpio --nopost -n -r "$scratch/root" -k 7.3.7-arch1-1.1-ghostos -c boot/initramfs/stock.conf -g "$scratch/initramfs-linux-ghostos.img"

The scratch root contains usr/lib/modules from the verified package and
a lib -> usr/lib link. mkinitcpio 42.2 produced a 51 MiB image (including
early microcode); lsinitcpio confirmed the release, 25 included modules,
and init, busybox, plymouthd and fsck.ext4.

Default initramfs SHA-256:
    8863b8fddd81f8b097b6ef125c39f4874a4838b3a31578ca0a0e0063d13216ec

The default image booted in QEMU/KVM under BIOS and OVMF UEFI with one
vCPU, 768 MiB RAM, no networking, and a separate writable disposable
ext4 virtio disk for each run. The actual udev, keymap, fsck and root
mount path ran before switch_root into static fixture init. The fixture
verified the root marker, ext4, existing sysfs mount and firmware mode:

    GHOST_INITRAMFS_OK release=7.3.7-arch1-1.1-ghostos mode=BIOS fs=ext4 sysfs=yes
    GHOST_INITRAMFS_OK release=7.3.7-arch1-1.1-ghostos mode=UEFI fs=ext4 sysfs=yes

The initial read-only virtual disk attempt failed fsck and the older
fixture exited with code 2 after root mounting. The successful retry
used writable disposable copies and checked sysfs instead of remounting
it; the original virtual disk template remained unchanged. Plymouth
display was disabled by the guest command line. No desktop or full
installed OS was tested.

Warnings in the normal build: missing drm_privacy_screen_register
module in drivers/platform and unconfigured consolefont. The fallback
build (-S autodetect) returned exit 1 because the normal user could not
read the installed mount.nfs/mount.nfs4 helpers, with additional
possible firmware warnings. The partial fallback file is NOT accepted
or suitable for deployment. Rebuild and test it in an authorized
installation environment; do not change host permissions to force it.

Authorized release signing still blocked. No host kernel installation,
signature-policy weakening, or GRUB changes were performed.

## Local ext4 recovery initramfs (2026-12-10)

The independent recovery profile boot/initramfs/ghostkernel-ext4-recovery.conf
is intentionally scoped to the currently supported ordinary local ext4
installation. It explicitly includes ext4 and broad keyboard/storage hooks,
without host autodetection, graphics splash or the generic filesystem hook
that requires the restricted NFS mount helpers. This is not a universal
fallback image or support for network roots, LUKS, LVM or RAID.

Using the same verified candidate package and private module root as the
normal initramfs test, mkinitcpio 42.2 generated the recovery image with
exit status zero:

    mkinitcpio --nopost -n -r "$scratch/root" -k 7.3.7-arch1-1.1-ghostos -c boot/initramfs/ghostkernel-ext4-recovery.conf -g "$scratch/initramfs-linux-ghostos-ext4-recovery.img"

The 54 MiB image includes 888 modules and early microcode. lsinitcpio
confirmed the release, init, busybox and fsck.ext4. SHA-256:

    29001042234133231bfcac6d92e8ff95404e47e976e56b2e79d9275291e46094

Both BIOS and UEFI KVM guests passed udev, fsck, real ext4 root mounting
and switch_root with module.sig_enforce=1 on the command line. Each used
its own disposable writable disk; the source template remained unchanged.
The fixture reported the correct release and firmware mode in both runs.

Possible missing firmware warnings remain for xhci_pci_renesas, wd719x,
bfa, qla1280, aic94xx, qed and qla2xxx. Actual hardware coverage is not
established. The failed generic fallback remains invalid. This profile
is not installed or enabled by default, and the independent stock Linux
recovery entry must be retained. Signing and full installed-system tests
remain blocked. No host permissions, kernel or GRUB settings were changed.

## Deployment preflight and signer handoff (2026-12-10)

Host preflight: ext4 root on NVMe, UEFI/vfat ESP, SecureBoot variable 0,
stock Linux still running. All 126 module names loaded at the time of
the audit resolved in the candidate scratch module tree. Each resolved
module had the expected candidate vermagic, nonempty signer metadata and
successful modprobe --show-depends resolution. This included NVMe,
amdgpu, Realtek RTL8821CE Wi-Fi, HDA and AMD ACP audio. These are static
compatibility checks, not cryptographic validation of every module or
physical device operation. The existing microphone problem is not
resolved by this result.

The pinned 152 MiB candidate is ready for authorized detached signing.
Transfer the package (not a private key) to the authorized signing
machine via a trusted channel. Use the same reviewed checkout and run:

    bash scripts/sign-ghostkernel-candidate.sh /path/to/linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst EC8BD28334A48E3115C43FF2925C7CC07B4B013E

The helper pins the verified package digest and filename, refuses root
or existing signatures, requires the current project secret key and
checks the resulting signature using the committed public key. Return
the package and adjacent .sig to the development host and run:

    python3 -B scripts/ghostkernel-verify-boot.py --require-project-signature /path/to/linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst

No signer is available on the current host; the helper cannot complete.
Do not share private key material or passphrases, import an unverified
key, or weaken package trust. A documented authorized key rotation is
a separate decision if the key is irrecoverably lost.

The ISO preflight also remains blocked by missing signatures for
calamares, ghostctl and ghostos-memory and the signed repository DB.
The existing three-package ISO repository validator intentionally
rejects extra packages. Do not copy the kernel there until the ISO
integration explicitly supports and verifies the fourth package.
The live boot entries, archiso initramfs presets, installer finalizer
and installed kernel policy need coordinated changes before a new
GhostKernel ISO is built. Full signed installed-system and physical
hardware tests must precede default-kernel selection. Retain stock
Linux and its recovery entry. No host boot changes were performed.

## Dual-kernel ISO source integration (2026-12-10)

The current candidate profile now requires both linux and the exact
validated linux-ghostos package. Both unsigned and signed local repository
inventory checks require the fourth package and pin its digest. Current
ISO provenance requires both kernels. Existing project trust requirements
are unchanged. BIOS and GRUB/UEFI live media have a separate GhostKernel
entry; stock Linux remains default, and PXE remains stock-only.

The installer finalizer requires both packaged kernel images, builds a
separate GhostKernel default and local-ext4 recovery preset, and explicitly
keeps stock Linux as the GRUB top-level kernel until installed and hardware
acceptance. New release evidence gates cover GhostKernel live/installed BIOS
and UEFI boot and independent stock recovery. These are source changes,
not completed runtime gates. A signed fourth package and signed repository
are still required before ISO construction. No host installation or boot
changes were performed.

## NVMe early-userspace validation (2026-12-10)

The exact packaged kernel image and the previously generated default
and ext4 recovery initramfs images passed four further QEMU/KVM boots
with an emulated NVMe controller (BIOS and OVMF UEFI for each profile).
Each guest used one vCPU, 768 MiB RAM, an isolated writable ext4 disk
copy and no network. The static post-switch_root fixture checked ext4,
sysfs, the root filesystem device number against /dev/nvme0n1, the
loaded nvme module, the actual firmware mode and the module signature
enforcement flag. All four reported:

    GHOST_NVME_OK release=7.3.7-arch1-1.1-ghostos mode=BIOS fs=ext4 sig_enforce=Y
    GHOST_NVME_OK release=7.3.7-arch1-1.1-ghostos mode=UEFI fs=ext4 sig_enforce=Y

The script pins all three input digests, rechecks them after testing,
and verifies the original disposable disk template remains unchanged.
Reproduce with the exact previously tested artifacts:

    bash scripts/ghostkernel-nvme-smoke.sh /path/to/bzImage /path/to/default-initramfs /path/to/ext4-recovery-initramfs

This exercises the candidate NVMe module and initramfs root discovery
rather than relying on built-in VirtIO storage. The disk is unpartitioned
and the test uses direct QEMU kernel loading. Actual laptop storage,
other hardware, installed-system boot and ISO integration remain
unverified. The authorized release signing key is still unavailable.
No host installation, reboot, trust or GRUB changes were made.

## Binary configuration audit and exact profile guard (2026-12-10)

The kernel's embedded configuration was independently extracted from the
finished candidate image using scripts/extract-ikconfig from the previously
authenticated Linux 7.3.7 source archive. The installed stock kernel's
/proc/config.gz was also read. The stock configuration SHA-256 matches
the pinned Arch config byte-for-byte:

    53425f7810565a8795f8d0e8b2f37eb8ea0a2c4c63fa25b36c198a365f681a4f

The extracted candidate configuration SHA-256 is:

    929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035

All 10,698 resolved symbols (including 824 explicitly disabled settings)
were compared. Exactly three changes were observed: HZ 1000 -> 250,
HZ_1000 y -> n, HZ_250 n -> y. All other resolved settings were identical.
The new verify-config guard now checks the entire symbol inventory and
exact delta, not just the protected subset. Regression tests reject
unexpected new, missing, altered, duplicate and malformed settings.
Future kernel profiles need an explicitly reviewed delta.

This strengthens the build policy without altering the existing package
or introducing an untested new kernel binary. It does not establish
hardware runtime compatibility or a performance gain. The candidate
remains unsigned; no host kernel or boot configuration was changed.

## Optional hardened runtime profile (2026-12-10)

Tested the existing exact GhostKernel image (SHA-256
6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f)
with the following opt-in kernel command-line settings:

    lockdown=integrity module.sig_enforce=1 init_on_alloc=1 init_on_free=1

Both BIOS and OVMF UEFI direct boots passed in isolated KVM guests
(one vCPU, 512 MiB, no disk or network). Static init checked the
running kernel release, firmware mode, active integrity lockdown,
module signature enforcement (Y), and unprivileged_bpf_disabled=2.
The serial log confirmed stack zero initialization, heap initialization
on allocation and free, and the kernel's W+X mapping check passed.
The test observed the existing BPF default, rather than changing it.
BPF value 2 disables unprivileged BPF but permits an administrator to
change the setting. The W+X check is not proof of all runtime mappings
remaining safe under arbitrary workloads.

Reproduce with the exact tested image:

    bash scripts/ghostkernel-hardening-smoke.sh /path/to/bzImage

This is an optional experimental runtime profile, not a new kernel
binary or deployed boot configuration. Integrity lockdown can restrict
debugging, tracing and other privileged interfaces; memory clearing on
free can increase CPU and memory-bandwidth costs. Measure these costs
and test device drivers, suspend, hibernation, desktop and recovery
before recommending the profile as default. Secure Boot and full
installed-system security are not validated by this test. No changes
were made to the host kernel, bootloader or package trust policy.

## Scheduler and memory microbenchmark (2026-12-10)

The exact previously verified stock and candidate images were compared
against the optional hardened candidate profile in 18 diskless,
networkless KVM runs (six rounds, cyclic balanced order, one vCPU,
512 MiB RAM, no active makepkg). The workload measures 20,000 pipe
round trips between two processes, then 32 anonymous 16 MiB mappings,
with one volatile write per 4 KiB page, MADV_NOHUGEPAGE, and unmapping.
It is a scheduler/IPC and memory lifecycle microbenchmark, not a
standalone scheduler latency measurement or a desktop workload.

Median measurements:

| Metric | Stock | GhostKernel | Hardened GhostKernel |
| --- | ---: | ---: | ---: |
| Pipe round trip (us) | 3.036 | 3.120 | 3.118 |
| Map/touch/unmap workload (ms) | 138.407 | 137.231 | 166.762 |
| VM process wall time (ms) | 1575.005 | 1563.112 | 1683.411 |

The default profiles are close in these tests; the hardened profile's
memory workload was approximately 21.5% slower than the default candidate.
The combined profile was tested, so that cost cannot be attributed
exclusively to init_on_free. The hardened boot log confirms heap
initialization on allocation and free. All per-run data and pinned
image identities are retained in
testing/ghostkernel/7.3.7.arch1-1.1-workload.json.

Keep the hardened profile optional pending broader measurements. Do not
claim a general speedup or tune the default scheduler based on this
small single-vCPU test. No new kernel binary, host boot changes, real
hardware or power measurements were made. Release signing remains
a separate prerequisite.

## AMD P-State physical baseline and acceptance screen (2026-12-10)

The candidate's embedded configuration retains CONFIG_X86_AMD_PSTATE=y,
CONFIG_X86_AMD_PSTATE_DEFAULT_MODE=3, ACPI CPPC, CPU frequency governors,
CPU idle and the AMD PMC module. These settings are unchanged from the
authenticated stock baseline. The actual laptop is still running stock
7.3.7-arch1-1, with AMD P-State active, amd-pstate-epp driver, performance
governor/EPP, AC connected and 100% battery. Three guarded five-second
single-logical-CPU probes on CPU 0 gave median average frequencies
4091.88, 4091.89 and 4091.89 MHz, and throughput 17,114,936,
17,226,470 and 17,183,700 iterations/second. Maximum observed CPU sensor
temperature was 70.75 C. No persistent below-minimum-frequency condition
was observed in any of these short runs. The earlier ~399 MHz observation
did not recur; its cause and permanent resolution are not established.

The new read-only comparison helper captures three guarded probes with
before/after policy snapshots and validates the pinned running release,
same logical CPU, active mode, frequency limits, AC power, governor/EPP,
starting temperatures and complete measurements. It flags candidate
throughput below 90% of the stock median or persistent low frequency.
This is a provisional screening threshold, not a production acceptance
guarantee or energy measurement.

    python3 -B scripts/ghostkernel-pstate-baseline.py capture --cpu 0
    python3 -B scripts/ghostkernel-pstate-baseline.py summary /path/to/baseline
    python3 -B scripts/ghostkernel-pstate-baseline.py compare /path/to/stock /path/to/ghost

Current stock baseline is retained locally under
work/ghostkernel/pstate-baseline.q1XVz5JU. Actual GhostKernel physical
comparison remains pending a signed, recoverable deployment. Do not
switch to passive mode, override frequency limits, disable thermal
controls or force a new kernel configuration based solely on the earlier
low-frequency incident. No live policy or boot changes were made.

## NVMe I/O scheduler comparison (2026-12-10)

The physical host currently uses the none scheduler, with mq-deadline,
kyber and bfq available; read-ahead is 128 KiB, nr_requests is 1023,
and the device is nonrotational. The candidate preserves all four
schedulers, NVMe, ext4 and writeback throttling from the pinned stock
configuration. No host settings were changed.

Eight direct KVM boots (four paired rounds, balanced scheduler order)
used exact pinned stock/candidate images, separate initramfs containing
their four NVMe modules, active module signature enforcement, one vCPU,
512 MiB RAM, no network and disposable 128 MiB ext4 raw disk files
attached through emulated NVMe with cache=none. Each scheduler was
selected and checked in the guest, then a single process wrote 8 MiB
using 4 KiB O_DIRECT writes followed by fsync, and read every block
in a deterministic permuted order. Block indices and final bytes
were checked. The file was removed and the directory synced before
the next workload. This measures queue-depth-one workload timing,
not throughput under concurrent load or physical SSD performance.

Median milliseconds (lower is better):

| Scheduler | Stock write+fsync | Candidate write+fsync | Stock read | Candidate read |
| --- | ---: | ---: | ---: | ---: |
| none | 142.951 | 141.309 | 104.511 | 97.746 |
| mq-deadline | 146.881 | 144.300 | 105.980 | 106.027 |
| kyber | 142.648 | 141.169 | 107.325 | 104.395 |
| bfq | 173.020 | 165.504 | 109.050 | 105.724 |

All 32 scheduler workloads passed. Both early failed attempts were
fixture errors (copied init lacked execute permission, and mkdir
rejected an existing initramfs directory). They are excluded from the
successful dataset. The script corrects both issues.

Raw per-run results and image/module hashes are recorded in
testing/ghostkernel/7.3.7.arch1-1.1-storage.json. Retain the existing
none policy pending signed physical deployment and broader workload
tests; the small observed differences do not justify an I/O policy
change or prove a general performance improvement. No new kernel
binary or physical storage benchmark was performed. Release signing
remains blocked.

## Experimental source patch 0001 (2026-12-10)

The first GhostOS-maintained source patch adds the read-only
/sys/kernel/ghostos_tick_hz ABI to kernel/ksysfs.c. It reports the actual
compiled CONFIG_HZ as a decimal integer, not userspace USER_HZ or
observed interrupt frequency. The patch also documents the ABI in
Documentation/ABI/testing/sysfs-kernel-ghostos. It introduces no writable
interface, scheduler change, hardware access or security-policy override.

Patch: kernel/patches/0001-ghostos-expose-configured-tick-hz.patch
SHA-256: 015c49595602fb2bf8e398272e102e7791f2c3fb1ddad326f74a084618d11d16

A private lab verified the exact previously authenticated Linux 7.3.7
archive, Arch patch and upstream config hashes, applied the Arch patch
then the GhostOS patch without fuzz, ran olddefconfig and verified the
entire 10,698-symbol reviewed configuration. Native Kbuild compiled
kernel/ksysfs.o successfully with the 250 Hz configuration. The object
contains both ghostos_tick_hz_show and ghostos_tick_hz_attr symbols.
Object SHA-256 (this build only):
2d1d9629f85d54e765038092cd11a661b51c5bc8d419b4e9f472081f88e21a72

Reproduce against the previously authenticated local stage:

    bash scripts/ghostkernel-patch-lab.sh work/ghostkernel/prepare.NfrsR69P

The lab preserves its scratch source and build log. Offline validation
pins the patch digest, checks the two-file scope and rejects modifications.
This patch queue is intentionally separate from the existing 1.1 candidate
recipe and package; a new uniquely versioned patched kernel must be
linked, booted, tested for the exact 250 newline sysfs value and 0444
permissions, and separately signed before ISO inclusion. Object
compilation does not prove the sysfs ABI works at runtime. No new
bootable image or package was generated, and no host kernel, bootloader
or trust changes were made.

## Separately versioned patched package path

The prepare-patched command constructs a separate 1.2 build stage from
the authenticated original stage. It re-authenticates the upstream
signed tag, copies the exact source archives, preserves upstream PGP
verification and adds the reviewed local patch to both checksum arrays.
The patch is applied after the Arch patch with zero fuzz. The expected
release is 7.3.7-arch1-1.2-ghostos; the existing 1.1 release recipe,
package and ISO digest pins remain unchanged.

    bash scripts/ghostkernel.sh prepare-patched work/ghostkernel/prepare.NfrsR69P
    bash scripts/ghostkernel.sh verify-source /path/to/prepare-patched.STAGE
    bash scripts/ghostkernel.sh build /path/to/prepare-patched.STAGE

Do not put the resulting unsigned 1.2 package into the active ISO
repository or install it over the 1.1 candidate. First extract its
kernel image to a private staging directory and test:

    python3 -B scripts/ghostkernel-tick-abi-smoke.py /path/to/1.2/bzImage

The ABI smoke test requires the exact 1.2 running release, reads
250 followed by a newline, checks mode 0444 and confirms write-open
is denied. The previous 1.1 image is a negative control using
--old-control. It must lack the new attribute. Both use diskless KVM
guests with BIOS and UEFI firmware configurations. Full package,
module, hardware and installed-system tests remain separate.

## Patched package acceptance (1.2)

The 1.2 build stage prepare-patched.EkacgKf0 was prepared at source
commit af3dc3505b6dd9387e36561eaf5267d3b082a7aa. Its reviewed recipe
SHA-256 is 3cf43b611ef1d8a23da956693aa126cea067b388d7cb124fb3d7c2b926144c02.
Source GPG, SHA-256 and BLAKE2 verification passed before compilation;
the resolved config SHA-256 matches the previous 250 Hz candidate
(929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035).
The running build log confirms the patch applied and kernel/ksysfs.o
compiled. Do not modify or restart this active stage.

After makepkg exits successfully and the complete package exists:

    python3 -B scripts/ghostkernel-verify-boot.py --patched /path/to/linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst

The verifier checks the exact 1.2 metadata, pinned recipe, complete
module inventory, archive scope, vermagic and signed/unsigned module
controls, then invokes the new tick ABI BIOS/UEFI smoke test on the
same extracted image. The package hash is checked before and after
guest tests. The default verifier still targets 1.1; cross-version
recipe hashes are rejected. The active ISO repository retains its
exact 1.1 digest pin. No new release eligibility is implied by this
development verifier. The full patched package and positive ABI
tests were not yet available at the time of this update.

## Experimental paired kernel and headers recipe (1.3)

A new opt-in prepare-headers variant retains the tick ABI patch and the
reviewed 250 Hz configuration and restores the upstream split headers
packaging function and BPF type-header generation. The kernel and headers
use release 7.3.7-arch1-1.3-ghostos and an exact dependency on
linux-ghostos=7.3.7.arch1-1.3. The headers do not advertise a generic
LINUX-HEADERS provider. This is intentionally a separate experiment:
headers and modules from different build revisions must not be mixed.

    bash scripts/ghostkernel.sh prepare-headers work/ghostkernel/prepare.NfrsR69P
    bash scripts/ghostkernel.sh verify-source /path/to/prepare-headers.STAGE

Preparation is not compilation. Do not build 1.3 concurrently with the
ongoing 1.2 build or publish either into the pinned 1.1 ISO repository.
The build entry now rejects an already active makepkg process as a
best-effort guard, not a cross-process lock. Before claiming DKMS
support, validate both complete packages, inspect headers for correct
version/generated config/Module.symvers, build a harmless out-of-tree
module in an isolated environment and demonstrate expected signature
policy in a disposable guest. The build-time module signing key must not
be included in headers or exported. Loading third-party modules with
enforced signatures requires an explicit, separately reviewed signing
and trust policy; do not disable verification. This is recipe work, not
compiled headers or verified DKMS compatibility.

## Headers archive acceptance preparation (1.3)

Before using the future headers package, inspect it with Python 3.14:

    python3 -B scripts/ghostkernel-headers-audit.py /path/to/linux-ghostos-headers-7.3.7.arch1-1.3-x86_64.pkg.tar.zst

The read-only inspector pins the 1.3 recipe digest
e9a6923bb95ea604f6fe4915feb2aff8a6912072643e6756a2a40498c7336fad,
the exact version dependency, generated release, reviewed config hash,
required Kbuild artifacts and the upstream vDSO layout. It rejects
unsafe archive entries, escaping/dangling symlinks, unexpected package
scope, module binaries, likely private key filenames and PEM private-key
markers. These key checks are heuristic, not proof that no secret exists.
The archive is never extracted or executed by this inspector.

Synthetic fixtures exercise acceptance and rejection, including wrong
metadata, missing files, key material and unsafe paths. CI runs these
with the existing Python 3.14 kernel-package job. The real 1.3 headers
are not built or tested yet. An actual matched kernel/headers build
and external-module compile/load test remain mandatory. The 1.2 build
is still active; do not restart or modify its stage.

## External module build fixture (2026-12-10)

A harmless GPL test module (kernel/tests/external-module) logs its
initialization and cleanup and provides no device access, hooks or
writable interface. The fixture compiled as an external object with
Kbuild against the separate 250 Hz patch-lab source tree. It was
repeated with bubblewrap, unshared namespaces, no network, no
capabilities, read-only headers and /usr, and a private writable
module directory. Both init_module and cleanup_module symbols were
present. The sandboxed object hash for the initial run was
4fe6b7f56fcd973e1b82d12a8c4e6608c0d7f56298e8ad0d5e87071428dd7c2d.

    bash scripts/ghostkernel-external-module.sh --object-lab work/ghostkernel/patch-lab.CqjG5Nff/linux-7.3.7

The full-module mode requires the future audited 1.3 headers, already
extracted into a private headers-lab.* tree. It requires a matching
release, config, Module.symvers and vmlinux, and checks the linked
module name, license, vermagic and absence of a signer. No build
runs concurrently with makepkg in full-module mode. There is no
unsandboxed fallback. The module is never installed, loaded or signed
by this helper. Object compilation does not establish final linking,
runtime compatibility, DKMS integration or acceptance under enforced
module signatures. The current 1.2 build remains untouched.

## External module trust boundary (2026-12-10)

The exact 1.1 candidate package and image were tested again in a diskless,
networkless BIOS KVM guest with module.sig_enforce=1. The lab derived two
disposable copies of the packaged loop module: one unsigned and one
signed with an independently generated one-day RSA X.509 certificate
using the local Kbuild sign-file utility and SHA-512. OpenSSL CMS
verified that the independent signature was mathematically valid for
the unchanged unsigned payload, without asserting certificate trust.
The private test key was deleted before starting the guest; it was
never enrolled or copied into the initramfs.

Observed results:

    GHOST_TRUST_UNSIGNED_REJECTED
    GHOST_TRUST_INDEPENDENT_REJECTED
    GHOST_TRUST_BUILTIN_ACCEPTED
    GHOST_TRUST_OK release=7.3.7-arch1-1.1-ghostos

Reproduce with the exact locally verified package and trusted build tool:

    python3 -B scripts/ghostkernel-module-trust-lab.py repo/x86_64/linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst work/ghostkernel/patch-lab.CqjG5Nff/linux-7.3.7/scripts/sign-file

### Proposed DKMS trust policy

- Treat the kernel's module-signing X.509 trust and the repository's
  OpenPGP package signature as distinct mechanisms.
- Preserve the built-in module signature checks. Do not export the
  ephemeral build signing key, include it in headers or disable signature
  enforcement as a workaround for third-party drivers.
- A separately managed external-module signing identity must be explicitly
  authorized by the owner and accepted by the target kernel through a
  reviewed trust mechanism. Do not assume a locally generated key or MOK
  is accepted merely because it can sign a module.
- Before enabling DKMS deployment, test an actual matched headers build,
  unsigned and untrusted-signer rejection, authorized-signer acceptance,
  removal and recovery, and relevant firmware/Secure Boot configurations.

The current candidate has module signature support enabled but does not
force enforcement by default; this lab explicitly requests it. This
test establishes negative trust controls on 1.1, not an approved external
module enrollment mechanism, actual DKMS compatibility or Secure Boot.
The 1.2 build remains active. No host module load, trust enrollment,
bootloader change or new package was performed. Release signing is
still blocked independently of the successful module trust test.

### Trust-verifier regression coverage

The module trust lab now validates a bounded guest result through a
separately testable function. CI runs two accepted synthetic transcripts
(including CRLF) and twelve rejected transcripts, covering missing,
duplicate, reordered and unexpected markers, wrong release, nonzero
exit and oversized output. These fixtures do not require KVM or signing
keys and do not replace the real guest test.

    python3 -B scripts/check-ghostkernel-module-trust.py

The exact 1.1 diskless KVM trust test was repeated after this change;
all three module trust controls passed again. No host trust or boot
configuration was modified. The 1.2 build is not yet validated.

### Paired 1.3 development acceptance path

When the 1.2 build and its acceptance tests are complete, build the
separate 1.3 recipe. Pass both finished sibling archives to:

    python3 -B scripts/ghostkernel-verify-boot.py \
      /path/to/linux-ghostos-7.3.7.arch1-1.3-x86_64.pkg.tar.zst \
      --paired-headers /path/to/linux-ghostos-headers-7.3.7.arch1-1.3-x86_64.pkg.tar.zst

The paired mode checks the headers archive first, enforces the exact
1.3 release and pinned recipe on both inspectors, then checks the kernel
archive, signed/unsigned module controls and the 250 Hz read-only ABI
under BIOS and UEFI. Both archive digests must remain unchanged.
The earlier 1.1/1.2 modes remain separate; eight new recipe rejection
fixtures and cross-release ABI transcript tests prevent mixing versions.
The existing 1.1 negative ABI control was repeated successfully under
both BIOS and UEFI.

Matching release and recipe do not prove that both packages originate
from the same build. This mode is development-only and deliberately
rejects the release-signature option until both package signatures
have a reviewed verification policy. Real 1.3 archives, positive ABI
boot results, external module linking/loading and physical validation
are still outstanding. The active 1.2 build and pinned ISO repository
remain unchanged.

### Split-package build context consistency

The 1.3 paired verifier now also compares the recorded makepkg format,
build timestamp, build/source directories, build tool/version, packager,
build environment and installed dependency inventory before guest boot.
Package-specific names and packaging options are not compared in this
step. Missing, ambiguous or mismatched shared fields fail acceptance.
Dependency ordering is normalized; duplicates are rejected. Raw build
metadata is supplied internally to the paired verifier, not added to
the standalone headers audit JSON.

Synthetic regressions cover eight mismatched and seven malformed
contexts, and the parser also accepted the real 1.1 package metadata.
This is a consistency check, not a cryptographic build attestation;
matching records could be reproduced or fabricated. Actual paired
1.3 packages and external module runtime validation remain outstanding.

## GhostKernel 1.2 completed development candidate (2026-12-10)

The separate source-patched package finished compilation and packaging.
The full package verifier exited successfully against the local artifact:

    work/ghostkernel/prepare-patched.EkacgKf0/packages/linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst

Package SHA-256:
a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f

Image SHA-256:
8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b

The 6,575 packaged modules matched modules.order. The package recipe
and metadata checks, compression integrity, vermagic, signed loop
module acceptance and unsigned loop module rejection passed. The
diskless BIOS and UEFI guests reported the exact 1.2 release and
/sys/kernel/ghostos_tick_hz value 250, mode 0444, write denied.
The package digest remained unchanged through verification.

The build log contains a trailing directory-execution shell error
after makepkg reported successful completion and cleanup. The
independently successful package verifier establishes artifact
acceptance, not a clean exit for that earlier wrapper invocation.

This remains an unsigned development package, not an installed-system
or Secure Boot qualification. The pinned 1.1 ISO repository and host
Arch kernel remain untouched. The next experiment is a freshly prepared
1.3 split kernel/headers build.

### GhostKernel 1.2 optional runtime hardening

The hardening smoke helper now supports an explicit --patched mode,
pinned to the independently verified 1.2 image SHA-256. Its original
1.1 mode retains its earlier hash and release. Both cross-version
image rejection controls passed before guest execution.

    bash scripts/ghostkernel-hardening-smoke.sh --patched /path/to/verified/1.2/bzImage

The exact 1.2 image extracted from the verified package passed diskless
BIOS and UEFI KVM tests with lockdown=integrity, module.sig_enforce=1,
init_on_alloc=1 and init_on_free=1. Guest evidence confirmed integrity
lockdown, module signature enforcement, unprivileged BPF disabled=2,
stack/heap initialization and the kernel W+X mapping check.

These are explicit optional boot settings in isolated guests, not
proof that they are enabled on the installed host or by default.
Secure Boot, physical hardware, full installed-system qualification and
authorized distribution signing remain outstanding. The active 1.3
build and pinned ISO repository were not modified.

### GhostKernel 1.2 GRUB and recovery qualification

The optical-media GRUB and GPT root smoke helpers now accept an explicit
--patched mode pinned to the verified 1.2 image SHA-256, while retaining
the original 1.1 mode. A wrong-version image was rejected before boot.

    bash scripts/ghostkernel-grub-smoke.sh --patched /path/to/1.2/bzImage /path/to/stock/vmlinuz
    bash scripts/ghostkernel-root-smoke.sh --gpt --patched /path/to/1.2/bzImage /path/to/stock/vmlinuz

Eight disposable KVM guest boots passed: the exact 1.2 GhostKernel and
the stock 7.3.7-arch1-1 recovery image each booted under BIOS and UEFI
from GRUB optical media, and each also booted a read-only ext4 root on
a synthetic GPT disk selected by PARTUUID. The virtual root digest
remained unchanged. The stock control image digest was
5ea29028e71e13730053292d57e482d02512ef942f6504fc5db9ab89629f13f2.

This is synthetic GRUB/recovery qualification, not testing of the
installed bootloader, physical storage, Secure Boot or a complete
GhostOS installation. No host disk or boot configuration was changed.

### GhostKernel 1.2 NVMe and initramfs runtime qualification

The verified 1.2 package was extracted into a private module root at
work/ghostkernel/initramfs-patched.QR3WMIA7. depmod and mkinitcpio
(--nopost -n, private root, explicit release) generated the tracked
stock and local-ext4 recovery profiles. Both completed successfully;
archive inventories confirmed the correct release, init, busybox,
fsck.ext4 and NVMe module.

Default image: 52840587 bytes
SHA-256: 82f6e907650bfe038be99fbcf81aab053d6af3f6477905b51429cd0b7639839c

Recovery image: 56330738 bytes
SHA-256: 195bd533569be938b86af21435c45737ff16117b532a0af437c32a17e793c944

The NVMe smoke helper now accepts --patched, with all three artifact
hashes pinned independently of 1.1. Swapping the two initramfs files
was rejected before guest boot. All four default/recovery BIOS/UEFI
KVM guests passed NVMe root discovery, ext4 switch_root and module
signature enforcement. Input and original virtual disk hashes were
unchanged. Reproduce using the exact tested images:

    bash scripts/ghostkernel-nvme-smoke.sh --patched /path/to/1.2/bzImage /path/to/default.img /path/to/recovery.img

The default build retained the DRM privacy-screen and console font
warnings. The recovery profile retained possible missing firmware
warnings for xhci_pci_renesas, wd719x, bfa, qla1280, aic94xx, qed and
qla2xxx. No physical storage, generic fallback, full installed-system
or Secure Boot qualification is claimed. No host boot files or module
directories were modified. The separate 1.3 build remains independent.

### GhostKernel 1.2 host module and firmware metadata audit

The private 1.2 module tree was inspected with the new read-only helper:

    python3 -B scripts/ghostkernel-hardware-audit.py work/ghostkernel/initramfs-patched.QR3WMIA7/root

All 132 module names loaded on the stock host at the time of the audit
resolved in the 1.2 tree, with matching vermagic, nonempty signer
metadata and dry-run dependency resolution restricted to the private
module tree. The audit included AMD graphics, Realtek RTL8821CE Wi-Fi,
NVMe, HDA and AMD ACP audio, USB and touch input. The report is local
to the private lab; only aggregate results are recorded here.

The host firmware inventory was checked against all declared firmware
names, including compressed files and wildcard declarations. AMDGPU
had 38 missing declarations out of 725, btmtk 1 out of 8 and btrtl 8
out of 50. All 47 missing declarations were already declared by the
corresponding stock modules; none was newly introduced by the candidate.
Declarations may refer to hardware variants not present on this host.
The firmware lookup fixtures are now included in CI.

This is a static compatibility check on a locally trusted extracted
tree, not cryptographic verification of each module, device-specific
firmware selection or actual operation. The microphone issue, suspend,
graphics, connectivity, physical NVMe and installed-system testing
remain unverified. No host modules were inserted or removed.

### GhostKernel 1.2 performance comparison preparation

The syscall and scheduler/memory benchmark helpers now support --patched
with the exact verified 1.2 release and image SHA-256, alongside the
original 1.1 mode. Both pin the stock control. The syscall helper also
rejects a non-exploratory run if makepkg is active at completion.

After the active 1.3 compilation has finished and the host is idle:

    python3 -B scripts/ghostkernel-benchmark.py --patched --stock /path/to/stock/vmlinuz --ghost /path/to/1.2/bzImage --rounds 6
    python3 -B scripts/ghostkernel-workload-benchmark.py --patched --stock /path/to/stock/vmlinuz --ghost /path/to/1.2/bzImage --rounds 6

The existing balanced workload compares stock, default GhostKernel and
optional hardened GhostKernel. It measures IPC, memory lifecycle and
VM wall time; the syscall helper measures getpid overhead and VM wall
time. These are guest microbenchmarks, not desktop or battery tests.
The new version identity and parser fixtures passed. Both actual image
hashes matched and both normal benchmark invocations refused the active
makepkg build. No 1.2 timing results or speedup claims are made yet.

### Installed transition: literal GRUB kernel/initramfs pairing

The read-only transition audit now reports distinct literal GRUB menu
pairs for stock default/fallback and GhostKernel default/local-ext4
fallback. It recognizes optional AMD/Intel microcode preceding the
initramfs and rejects mismatched basenames, different parent paths,
variable image paths, unexpected additional images, duplicate kernel or
initrd commands and incomplete entries. Eight negative fixtures and
the existing package/preset fixtures passed.

    python3 -B scripts/ghostkernel-transition.py

This deliberately conservative scanner is not a GRUB shell interpreter:
MATCH means a literal pair was observed, not that the entry is reachable,
selected, correct for the actual filesystem, or bootable. Unreadable
configuration is UNKNOWN. The actual host still reports stock
7.3.7-arch1-1, matching stock kernel images and preset, no installed
linux-ghostos package, and unreadable GRUB/initramfs contents for the
ordinary user. The dual-artifact readiness gate remains false.
No privilege escalation, kernel installation, boot-default or rollback
mutation was performed. Signing and installed/physical runtime tests
remain required before primary kernel selection.

### GhostKernel 1.2 authorized signing handoff

The candidate signing helper now supports --patched, pinning the exact
verified 1.2 archive name and SHA-256. The signed boot verifier also
requires an exact accepted archive identity for 1.1 or 1.2, in addition
to the existing authorized OpenPGP signature policy. A signed rebuild
with a different digest is not automatically accepted.

On the authorized signing machine, using this reviewed checkout:

    bash scripts/sign-ghostkernel-candidate.sh --patched /path/to/linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst EC8BD28334A48E3115C43FF2925C7CC07B4B013E

Return the unchanged package and adjacent detached signature, then run:

    python3 -B scripts/ghostkernel-verify-boot.py --patched --require-project-signature /path/to/linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst

The 159143304-byte local archive matched its pinned digest. The signing
helper stopped because the authorized secret key was unavailable; the
signed-mode verifier also rejected the unsigned package before guest
boot. Two accepted and five rejected identity fixtures passed. No
signature was created, no key was generated or exported, and no trust
policy was changed. The ISO repository remains pinned to 1.1; moving to
1.2 is a separate release decision after authorized signature and
installed-system qualification. The 1.3 pair is not yet eligible.

### Audited 1.3 headers extraction and external module lab

The new helper joins the static headers archive audit to the existing
isolated Kbuild probe:

    python3 -B scripts/ghostkernel-headers-module-lab.py /path/to/linux-ghostos-headers-7.3.7.arch1-1.3-x86_64.pkg.tar.zst

Use only a finished locally trusted package after paired kernel/headers
acceptance. The helper refuses root and active makepkg, checks the
versioned filename, snapshots the archive in a private directory,
audits the snapshot and extracts only the build subtree with Python's
tar data filter. It checks the extracted configuration and original
archive digest, then invokes the existing read-only headers sandbox
for the unsigned external probe. No host module is loaded or installed.
The archive audit now also rejects members nested below regular files
or other non-directory members.

Synthetic extraction and non-directory parent rejection passed, along
with the existing headers and package regression suites. The actual
1.3 build remains active, so full external-module linking is untested.
The helper does not establish cryptographic build provenance or
authorize module signing, enrollment, DKMS deployment or release.

### External probe ELF and imported-symbol contract

The 1.3 external module lab now checks the linked probe with
ghostkernel-module-abi.py. It requires ELF64 little-endian x86-64
relocatable format, .modinfo and .BTF sections, and resolves all
undefined imports against the matched headers Module.symvers.
The deliberately small GPL fixture requires built-in exports without
namespace imports or module dependencies. It rejects unknown symbols,
duplicate records, unexpected providers and unexpected version CRCs.
The reviewed kernel config has CONFIG_MODVERSIONS disabled; this is
not a symbol CRC compatibility guarantee. The probe and export table
digests and resolved imports are recorded in the private lab ABI JSON.

The offline fixtures passed one valid and twelve rejected symbol cases.
The existing compiled probe object also passed ELF identity inspection,
and its three imports were parsed against a synthetic export table.
This is not a test of the actual 1.3 export table or final linked module.
Those remain pending the active build. The check does not authorize
external module loading, signing, DKMS or deployment.

### GhostKernel 1.2 independent module signer trust controls

The module trust lab now supports --patched, binding the package, image
and guest release to the verified 1.2 candidate. The original 1.1 mode
remains available. The patched candidate pin and cross-release result
fixtures passed.

    python3 -B scripts/ghostkernel-module-trust-lab.py --patched /path/to/linux-ghostos-7.3.7.arch1-1.2-x86_64.pkg.tar.zst /path/to/trusted/local/sign-file

The actual 1.2 diskless BIOS guest rejected the unsigned loop fixture
and the independently signed loop fixture, then accepted the original
module signed by the kernel build identity. OpenSSL CMS verified the
independent signature against the unchanged payload before boot;
the disposable private key was removed and never enrolled.
All three trust controls passed with module.sig_enforce=1.

This establishes negative signer trust controls for the exact 1.2
candidate, not successful DKMS enrollment or acceptance of a separately
authorized external module signer. No host trust, boot or module state
was modified. The actual 1.3 headers and authorized signing path remain
pending.

### Read-only DKMS deployment readiness screen

The new ghostkernel-dkms-preflight.py helper inspects the pinned 1.2
kernel image and exact embedded configuration (independently extracted
and checked against the reviewed configuration SHA-256). It separates
candidate configuration from running-host observations and records
explicit outstanding deployment prerequisites. It never enrolls keys,
changes signature enforcement, installs DKMS or loads a module.

The observed host still runs stock 7.3.7-arch1-1. Secure Boot is disabled,
runtime module signature enforcement is N, DKMS and mokutil are absent,
and no installed 1.3 headers are present. Keyctl and OpenSSL are
available; keyring queries were unavailable to the ordinary user.
That does not establish whether any certificate is trusted or absent.

The candidate supports module signatures, SHA-512, built-in and secondary
trust, machine/platform keyrings and UEFI key loading. MODVERSIONS and
forced signature enforcement are disabled; the previous guest trust
tests explicitly enabled enforcement. These configuration capabilities
are not proof of an external certificate enrollment mechanism.

The screen deliberately reports dkms_ready=false until verified 1.3
artifacts, authorized external signer acceptance, DKMS install/removal
and recovery tests, and physical acceptance are established. Offline
configuration and Secure Boot parsing fixtures passed. The local report
is retained under the private initramfs lab. Repository OpenPGP signing
is independent and remains blocked. No installed host state changed.

### Explicit security configuration regression audit

The security configuration reporter compares the exact reviewed 1.2
resolved configuration (previously extracted from the verified binary)
with the authenticated stock baseline. It checks the complete 10,698
symbol inventory, including 824 disabled settings, and permits only
the three reviewed 250 Hz configuration changes. An explicit policy
also verifies 30 compiled security features and six reviewed defaults.

The report distinguishes build-time capability from runtime policy:
module signature enforcement and lockdown are not forced by default;
heap-free initialization, page table checking and MODVERSIONS are
disabled; SELinux and AppArmor are compiled in but not selected in
the default LSM list. No defaults were changed. The existing opt-in
hardened guest profile remains separate.

All 72 missing/changed security-setting mutations were rejected by
the new CI fixtures. The real reviewed configuration passed.
This is static configuration evidence, not proof of runtime
enforcement, vulnerability absence or physical hardware compatibility.

### GhostKernel 1.2 guest runtime privilege boundary

The pinned 1.2 kernel passed a new diskless, networkless BIOS and OVMF
UEFI runtime policy fixture. The guest explicitly sets kptr_restrict=2,
dmesg_restrict=1 and yama.ptrace_scope=1, reads those settings back and
checks unprivileged_bpf_disabled=2 and module signature enforcement.
A child drops supplementary groups, UID and GID to 65534, then verifies
that writes to the four tested sysctl interfaces are denied, BPF map
creation and kernel log reads return EPERM, and the first kallsyms
address is masked. A no-new-privileges seccomp filter blocks getppid
while allowing the getpid control syscall. All five markers passed
under both firmware modes.

    python3 -B scripts/ghostkernel-runtime-policy.py /path/to/verified/1.2/bzImage

The initial UEFI run produced the expected guest markers but its
firmware terminal escape sequences caused a parser rejection. The
parser now removes only leading CSI sequences and still requires exact
ordered markers, correct release and firmware mode, successful exit,
and bounded output. Both guests passed on rerun. Four accepted and
fourteen rejected transcript fixtures passed.

These are guest-only opt-in restrictions, not default installed
sysctls, a full ptrace enforcement test, proof of every symbol address
being masked, or a comprehensive security assessment. No host sysctl,
kernel, module or bootloader changes were made.

### Capability drop and Landlock filesystem isolation

The 1.2 runtime policy guest now checks that a child running as UID/GID
65534 has zero effective, permitted and inheritable capabilities and
cannot regain UID 0. The child also applies a Landlock ruleset for file
read/write access after setting no_new_privs. Two disposable guest files
are initially readable and writable by that child; after applying the
ruleset, reading and writing the permitted file still succeeds while
opening the outside file for either operation returns EACCES. The
existing seccomp and sysctl controls also passed.

Both BIOS and UEFI KVM guests passed all seven ordered control markers.
The transcript regression suite now rejects omission of each individual
marker in addition to the earlier negative controls. This is a minimal
process-scoped filesystem test, not a full filesystem sandbox policy:
existing open descriptors, additional access rights, namespace
isolation, real service confinement and installed-system defaults are
not established. No host permissions or kernel settings were changed.

### Process and UTS namespace isolation

The pinned 1.2 guest runtime suite now verifies that a privileged
disposable child can create a separate UTS namespace and change its
hostname without changing the parent namespace's hostname. The
unprivileged child is denied direct UTS namespace creation. A distinct
live guest target running as UID/GID 65533 is synchronized before the
UID/GID 65534 child tests signal permission (kill with signal zero) and
ptrace attachment. Both requests return EPERM; the privileged parent
then terminates and reaps the disposable target.

All ten ordered runtime control markers passed in BIOS and UEFI guests.
Four valid and 36 invalid transcript fixtures passed. The signal-zero
test checks permission without sending a signal. These results cover
cross-UID access and direct UTS namespace creation, not same-UID ptrace
policy, user namespace creation, PID/network/mount namespace isolation
or full installed service confinement. No host namespaces, processes,
permissions or boot configuration were modified by the guest.

### PID, mount and network namespace isolation

The exact 1.2 runtime policy guest now tests three additional
namespace boundaries. A child in a new PID namespace observes PID 1
and parent PID 0. A private mount namespace overlays a disposable
directory with tmpfs; the original namespace retains its original file
and cannot see the newly created directory. A TCP listener reserves a
local port, a second bind in the original network namespace returns
EADDRINUSE, and the same bind/listen succeeds in a newly created
network namespace. No network packets are transmitted.

Both diskless BIOS and OVMF UEFI KVM guests passed all 13 ordered
control markers, with four accepted and 42 rejected transcript
fixtures. These are targeted privileged guest namespace controls,
not complete container confinement, user namespace authorization,
network routing or firewall verification. No host namespaces,
mounts, network settings or boot configuration were modified.

### Cgroups v2 resource enforcement

The exact 1.2 runtime policy guest now mounts a disposable cgroup v2
hierarchy and enables pids, cpu and memory controllers. Separate
child cgroups test a one-process limit (fork returns EAGAIN and
pids.events max increases), a 20 ms per 100 ms CPU bandwidth quota
(the bounded 600 ms workload increases nr_throttled and
throttled_usec), and a 24 MiB memory limit with zero swap (a bounded
48 MiB anonymous allocation with page touches triggers a cgroup
OOM kill, verified through SIGKILL and memory.events oom_kill).
Each disposable group is removed and the hierarchy unmounted.

Both BIOS and UEFI diskless KVM guests passed all 16 ordered runtime
control markers. Four valid and 48 rejected transcript fixtures
passed. This tests resource enforcement on the pinned development
kernel, not installed systemd service policies, throughput guarantees,
all memory pressure behavior or physical hardware qualification.
No host resource limits, processes, mounts or boot settings changed.

### Cgroup v2 block I/O control

The runtime policy lab now attaches only a newly created 16 MiB
read-only virtio block fixture, with no guest network interface or
host block device. The guest verifies the device size and read-only
flag, enables the io controller, sets and reads back a 2 MiB/s
read bandwidth limit, and performs 4 MiB of aligned direct reads.
The test requires at least one second elapsed and at least 4 MiB
accounted in io.stat. The parent verifies the fixture digest remained
unchanged. This is a bounded quota/accounting smoke check, not an
accurate throughput benchmark or a comprehensive storage QoS test.

An initial guest run failed because the fixture setup assumed /dev
did not already exist; accepting EEXIST resolved the setup error.
Both BIOS and UEFI passed all 17 ordered runtime control markers on
rerun. Four accepted and 50 rejected transcript fixtures passed.
Existing Luna service units have no explicit TasksMax, MemoryMax,
CPUQuota or IOWeight settings. Service-specific resource limits
remain a separate deployment decision requiring workload measurements
and installed-system validation. No service or host settings changed.

### Luna service resource policy integration

The three source and ISO user-service units now specify task budgets
of 512 for the core assistant, 256 for the workspace UI and 128 for
the wake listener, with explicit memory and task accounting. TasksMax
counts threads as well as processes. These are conservative initial
budgets, not measured peak workload guarantees. The host's active
core service showed approximately 14 MiB current memory and one task;
the wake service showed approximately 96 MiB current memory and two
tasks, with a historical peak of approximately 745 MiB. The core can
spawn an Ollama backend, so no hard memory or CPU quota was imposed.
The host user application slice did not expose the io controller;
no I/O quota or weight is imposed either.

The installed systemd verifier reported that CPUAccounting= is
obsolete and ignored, so that directive was removed; the current
systemd tracks CPU usage without it. The revised units passed native
user-unit verification, synchronized ISO checks and 21 negative
resource-policy fixtures. Source-only release validation now includes
the resource policy fixtures. Installed service units were not
reloaded or restarted. Real model inference, coding jobs, UI/voice
latency and task peaks must be measured before adopting stricter
budgets or claiming installed-service resource enforcement.

### Passive Luna service resource profiling

The read-only helper samples fixed Luna user units using systemd
accounting and reports sampled memory/task peaks, service lifetime
memory peaks, interval CPU utilization relative to one core, and
installed versus proposed task budgets. Missing or inactive service
measurements are unknown, not zero. CPU deltas are discarded across
service invocation changes, counter resets and invalid intervals.

    python3 -B scripts/luna-service-profile.py --samples 5 --interval 1

Five live samples over 4.062 seconds showed the active core at
approximately 14.1 MiB with one task and zero measured interval CPU
consumption, and the wake service at up to 96.5 MiB, three tasks and
2.264–4.089 percent of one CPU. The wake service lifetime memory peak
was approximately 745 MiB. The UI was inactive. All three installed
task limits remained 8598, rather than the proposed 512/256/128.
No service was started, stopped, reloaded or changed. This short
passive sample does not qualify inference, voice or coding workload
peaks, and must not be used to set hard memory or CPU quotas.

Parser, restart/counter and budget fixtures passed; release source
validation now includes the profiler fixture. The local sample report
is retained in the ignored work directory.

### Build-aware Luna workload profiling

The new workload wrapper provides a fixed status-protocol smoke test
with service resource snapshots and an explicit inference/synthetic
voice audit mode. The inference mode checks for active makepkg before,
during and after the audit and stops its audit child if compilation
starts. This is a best-effort contention guard, not an exclusive host
reservation. It never kills the kernel build or other user workloads.
The existing explicit inference audit can start Ollama and change its
temporary model residency.

    python3 -B scripts/luna-workload-profile.py
    python3 -B scripts/luna-workload-profile.py --inference

The live status-only check passed five readiness requests, with
exploratory request times of 0.300–2.019 ms and sampled core memory
of approximately 14.6 MiB with one task. No inference was launched;
the explicit inference mode correctly refused the active 1.3 build.
Installed task budgets remain unchanged. Neither mode alone qualifies
real-world service performance; an external backend's resource use
may not be attributed to the Luna service. Offline protocol, readiness
and active-build rejection fixtures passed and are included in
source-only validation. No service or kernel settings were changed.

### GhostKernel 1.3 paired development acceptance

The new acceptance collector requires a completed private 1.3 staging
directory with the reviewed build-source commit and recipe hash. It
refuses active makepkg, missing packages and a dirty checkout. It
records both package hashes, runs the paired archive and boot verifier
(including signed/unsigned module controls and BIOS/UEFI tick ABI),
then runs the isolated full unsigned external module compilation.
Each phase requires successful exit and exact ordered evidence markers.
Artifacts and test checkout are rechecked before writing a private
report with log hashes, kernel image hash, and release_ready=false.

    python3 -B scripts/ghostkernel-paired-acceptance.py work/ghostkernel/prepare-headers.0jWtU8Fr

The observed build remains active, with no finished packages yet.
The reviewed recipe and staged profile hashes matched their recorded
inputs. The collector correctly refused execution during compilation.
Two accepted and 19 rejected synthetic evidence fixtures passed.
Real paired package acceptance remains untested until the build
finishes. The collector is a best-effort local development guard,
not a cross-process lock or cryptographic provenance verification.
Authorized signatures, trusted external module loading, DKMS,
installed-system and physical hardware testing, and ISO validation
remain separate release requirements.

### Acceptance evidence hardening

The package boot verifier now requires exact ordered guest markers,
rejects duplicate/unexpected markers and kernel panic text, and only
then prints normalized success evidence. The paired acceptance
collector rejects contradictory release or package markers even if
all expected markers also appear, and requires the tick ABI image
digest to match the package verifier's extracted image digest.
The new boot transcript fixtures passed one valid and ten rejected
cases; paired acceptance fixtures passed two valid and 23 rejected
cases. The exact 1.2 package was independently retested: all 6575
module inventory entries matched, the unsigned loop module was
rejected, the trusted signed module loaded, and BIOS/UEFI tick ABI
checks passed. The 1.3 package pair remains under compilation;
its actual acceptance and external module build are still pending.
No release authorization or installed-system change was performed.

### Interrupted 1.3 development build recovery

The 1.3 compilation stopped before packaging on December 10; the
host was subsequently rebooted. The prepared source tree survived,
with the reviewed recipe/configuration hashes and expected kernel
release intact. The resume-headers command permits incremental
recovery of this specific reviewed 1.3 development stage only. It
requires an empty package directory, clean reviewed checkout, original
source revision, unchanged recipe inputs and exact configuration,
checks the applied GhostOS patch, and reauthenticates the upstream
source archives in a temporary keyring before makepkg --noextract.
No signature/checksum bypass flags are used. The retained worktree
and intermediate objects are not independently authenticated; a
resumed build is not equivalent to reproducible clean-build evidence.
Do not promote it without separate package acceptance and release
qualification. A failed resume must not be silently treated as success.

    bash scripts/ghostkernel.sh resume-headers work/ghostkernel/prepare-headers.0jWtU8Fr

No installed kernel or bootloader changes are involved.

### Incremental build history in acceptance evidence

The paired collector records the local resume log digest and explicitly
labels a completed incremental recovery. If resume.log is present,
the collector requires ordered source-signature verification, resume,
build-start and wrapper-completion markers and refuses logged makepkg
errors. The log identity is rechecked after acceptance. If the log is
absent, the build history is unconfirmed, not assumed clean. These
local markers do not authenticate intermediate objects; clean-build
provenance remains pending in either case. The active recovery log
was correctly rejected as incomplete. Offline history fixtures passed.

### Read-only 1.3 build status

    python3 -B scripts/ghostkernel-build-status.py work/ghostkernel/prepare-headers.0jWtU8Fr

The status command checks the reviewed stage identity, stage-local
makepkg process working directory, package presence and bounded
build-log completion/error markers. It distinguishes running,
interrupted, partial, failed, and awaiting-acceptance states.
Presence of two packages never implies acceptance or release
readiness. Nine classification fixtures passed, and the live
recovered build was reported as active with both packages absent.
The installed makepkg implementation records SOURCE_DATE_EPOCH
as builddate for each split member; matching build context remains
a metadata check, not proof of same-build cryptographic provenance.

### Read-only deployment blocker inventory

    python3 -B scripts/ghostkernel-deployment-readiness.py work/ghostkernel/prepare-headers.0jWtU8Fr

This combines reviewed stage status, KVM access, installed stock
kernel artifact checks, literal GRUB pairing, and an exact authorized
signer metadata lookup. It never authorizes deployment. A matching
key listing does not prove signing capability. The current live
screen confirmed KVM access, the running stock kernel and matching
stock kernel image/preset. Initramfs and GRUB pairing remain unknown
under ordinary user access. The authorized secret key lookup did
not succeed, and no authorized 1.3 signature policy exists yet.
Both packages remain absent during compilation. Sixty offline
gate combinations passed; the remaining acceptance, clean-build,
signing, recovery and physical hardware gates are not waived.

### Root-owned cgroup privilege boundary

The runtime guest now places a disposable worker inside a root-owned
cgroup with process, CPU and memory limits, drops its credentials and
capabilities, and confirms its cgroup membership. It checks that the
worker cannot open the quota, migration and subtree-control files for
writing, create a child cgroup, or fork beyond its one-task budget.
The privileged guest parent checks the limits remain unchanged and
the pids controller recorded the denied fork before removing the group.
This is a non-delegated cgroup privilege test, not a test of every
systemd delegation or service configuration. Both BIOS and UEFI KVM
runs passed all 18 runtime markers on the pinned 1.2 image; four
valid and 52 rejected transcript fixtures passed. No host cgroups or
service policies were changed. The 1.3 build is still incomplete.

### System V IPC namespace isolation

The runtime policy guest creates a private fixture message queue
under a fixed System V IPC key. A child confirms that the original
queue is visible before unsharing its IPC namespace, and that the
same key is absent after unsharing. The child creates an independent
queue under that key and sends/receives its own message. The parent
checks that its original message is unchanged and that no additional
messages appeared. Both queues are removed; all operations occur
inside the disposable guest. This verifies System V message queue
isolation, not every IPC mechanism or user-namespace configuration.
All 19 ordered runtime security markers passed under BIOS and UEFI
on the pinned GhostKernel 1.2 image; four valid and 54 rejected
transcript fixtures passed. No host IPC objects were created.

### User namespace privilege boundary

A disposable guest worker drops its original UID/GID and capabilities,
then creates a user namespace. The privileged guest parent provisions
only a single UID/GID mapping (namespace root to outer UID/GID 65534)
with setgroups denied. The worker confirms namespace-local UID 0
and CAP_SYS_ADMIN, but cannot read an outer-root-owned 0600 fixture,
open the outer kernel pointer restriction for writing or signal outer
PID 1. A private UTS namespace and hostname change provide a positive
control for namespace-local authority; the original hostname and file
remain unchanged. The initial self-mapping attempt was denied in the
guest; no security restriction was relaxed to make the test pass.
Both BIOS and UEFI runs passed all 20 runtime markers on the pinned
1.2 image. Four valid and 56 rejected transcript fixtures passed.
This is a deliberately parent-provisioned user namespace test, not a
qualification of arbitrary unprivileged mapping or all namespace
policies. No host UID mappings or kernel settings were changed.
