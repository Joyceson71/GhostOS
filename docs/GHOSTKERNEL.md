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
