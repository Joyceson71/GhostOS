# GhostOS independent kernel (experimental)

Version 0.0.2 is a freestanding x86-64 kernel, separate from the
Linux-derived GhostKernel. GRUB supplies the Multiboot2 handoff;
the kernel itself is not Linux, does not link libc, and does not
run as a process on another operating system. It is not yet a
replacement for the existing GhostOS desktop.

## Build and test

From this directory, on an x86-64 Linux development host with GNU
gcc/binutils/make, grub-file, grub-mkrescue, xorriso and both GRUB
platforms installed:

    make check
    make iso
    bash smoke.sh

The smoke test also requires QEMU/KVM and the Arch OVMF firmware
files in /usr/share/edk2/x64. It runs BIOS and UEFI in separate
disposable guests without host disk or network passthrough.
The test-only ISO exits through QEMU's debug device; a separate panic
ISO deliberately triggers an invalid opcode and must exit with the
expected fault transcript. The normal ISO prints boot status and halts. Test and regular kernel builds are
separate. Generated outputs live in ignored build/.

For a serial console on the normal image:

    qemu-system-x86_64 -m 128 -cdrom build/ghost-native.iso -boot d -display none -serial stdio -monitor none -nic none

Terminate QEMU with Ctrl+C after observing the boot message.

## What works

- Multiboot2 header and 32-bit entry, GDT, private bootstrap stack.
- Long-mode transition using PAE paging and the first GiB identity map.
- Freestanding C entry, COM1 serial console and bounded boot tag checks.
- No unresolved external symbols; ELF load segments marked RX/RW.
- A 256-entry IDT with exception-specific entry stubs, resumable INT3,
  and fail-stop diagnostics reporting vector, error code and RIP.
- Multiboot2 memory-map parsing and a 4 KiB physical page allocator
  for available RAM below 1 GiB, excluding the first 16 MiB, the boot
  information block and pages overlapping reserved regions.
- Allocation/free/reuse self-test, including zeroing, independent
  writes, invalid free and double-free rejection.
- Actual BIOS and UEFI test boots and separate invalid-opcode panic
  controls, with exact expected transcripts and exit codes.

UEFI may print a GRUB video-mode warning on a headless guest; serial
output is available. No framebuffer driver exists. The bootstrap
identity map uses writable/executable large pages, not enforced W^X.
The allocator is single-CPU bootstrap code, supports no boot modules,
and does not yet manage RAM above 1 GiB. Exception paths other than
INT3 and invalid opcode have not been exercised; no TSS or dedicated
double-fault stack exists. Maskable interrupts remain disabled; no
interrupt controller, scheduler, syscalls, process isolation, filesystem, drivers,
userspace, Linux ABI, or Secure Boot qualification exist yet.
The kernel halts after initialization. Do not install it over a
working kernel or use it for sensitive workloads.

## Development order

1. Completed bootstrap IDT, exception diagnostics and physical page allocator.
2. Add parser edge-case tests, robust exception stacks and full memory discovery.
3. Separate virtual memory permissions and enforce W^X.
4. Interrupt controller and timer; scheduling and kernel threads.
5. User mode, syscalls, process isolation and initial userspace.
6. Storage, filesystems, input, display and network drivers.

Keep this project separate from the current GhostKernel packages.
Production replacement will require a working userspace and driver
ecosystem; Linux applications will not run on this kernel automatically.
