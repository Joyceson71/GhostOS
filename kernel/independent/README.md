# GhostOS independent kernel (experimental)

Version 0.0.1 is a freestanding x86-64 kernel, separate from the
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
The test-only ISO exits through QEMU's debug device; the normal ISO
prints boot status and halts. Test and regular kernel builds are
separate. Generated outputs live in ignored build/.

For a serial console on the normal image:

    qemu-system-x86_64 -m 128 -cdrom build/ghost-native.iso -boot d -display none -serial stdio -monitor none -nic none

Terminate QEMU with Ctrl+C after observing the boot message.

## What works

- Multiboot2 header and 32-bit entry, GDT, private bootstrap stack.
- Long-mode transition using PAE paging and the first GiB identity map.
- Freestanding C entry, COM1 serial console and bounded boot tag checks.
- No unresolved external symbols; ELF load segments marked RX/RW.
- Actual BIOS and UEFI test boots, exact success transcript and exit code.

UEFI may print a GRUB video-mode warning on a headless guest; serial
output is available. No framebuffer driver exists. The bootstrap
identity map uses writable/executable large pages, not enforced W^X.
Boot info bounds are checked but the physical memory map is not yet
interpreted. Interrupts remain disabled; no IDT, allocator,
scheduler, syscalls, process isolation, filesystem, drivers,
userspace, Linux ABI, or Secure Boot qualification exist yet.
The kernel halts after initialization. Do not install it over a
working kernel or use it for sensitive workloads.

## Development order

1. Exception handlers, IDT, CPU state and panic diagnostics.
2. Parse physical memory map and reserve kernel/boot structures.
3. Physical page allocator and separate virtual memory protections.
4. Interrupt controller and timer; scheduling and kernel threads.
5. User mode, syscalls, process isolation and initial userspace.
6. Storage, filesystems, input, display and network drivers.

Keep this project separate from the current GhostKernel packages.
Production replacement will require a working userspace and driver
ecosystem; Linux applications will not run on this kernel automatically.
