# GhostOS independent kernel (experimental)

Version 0.0.41 is a freestanding x86-64 kernel, separate from the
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
expected fault transcript. The normal ISO prints boot status and enters the native serial shell. Separate write, rodata, NX and null-page test images deliberately trigger page faults. The smoke runner requires the exact fault address, vector and error code. Test and regular kernel builds are
separate. Generated outputs live in ignored build/.

For a serial console on the normal image:

    qemu-system-x86_64 -m 128 -cdrom build/ghost-native.iso -boot d -display none -serial stdio -monitor none -nic none

The normal image accepts commands at the ghost> prompt. Use halt to stop the guest kernel, then Ctrl+C to exit QEMU. The shell is a supervisor-mode monitor, not a login service.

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
- Legacy 8259 PIC remapping and IRQ0 handler, 100 Hz nominal PIT
  channel 0, interrupt acknowledgement and timer mask/unmask self-test.
- Round-robin scheduler supporting cooperative yields and IRQ0-driven
  preemption, four worker slots plus bootstrap, independent 16 KiB stacks,
  context switching and thread lifecycle.
- Ring 3 execution, a 64-bit TSS and dedicated entry stack, isolated
  user mappings, and a small INT 0x80 syscall ABI.
- Actual BIOS and UEFI test boots and separate invalid-opcode panic
  controls, with exact expected transcripts and exit codes.

UEFI may print a GRUB video-mode warning on a headless guest; serial
output is available. No framebuffer driver exists. The early bootstrap temporarily uses writable/executable large pages. The kernel then installs its own protected identity map, enabling EFER.NXE and CR0.WP. The first 16 MiB uses 4 KiB pages with RX code, RO/NX constant data, RW/NX data and an unmapped null page; the remainder below 1 GiB uses RW/NX 2 MiB pages. This enforces W^X for these mappings, not a complete physical-address policy. Reserved physical holes are still mapped in the supervisor address space. A dedicated two-page user address space exists; a general dynamic virtual mapping API does not.
The allocator is single-CPU bootstrap code, supports no boot modules,
and does not yet manage RAM above 1 GiB. Exception paths other than
INT3, invalid opcode and the four page fault controls have not been exercised; no TSS or dedicated
double-fault stack exists. The timer self-test temporarily enables interrupts
and unmasks IRQ0; all PIC lines are masked and IF is cleared afterward.
There is no APIC/IOAPIC routing, SMP, general device driver framework,
userspace, Linux ABI, or Secure Boot qualification exist yet.
The normal kernel enters the serial monitor after initialization. Do not install it over a
working kernel or use it for sensitive workloads.

## Development order

1. Completed bootstrap IDT, exception diagnostics and physical page allocator.
2. Add parser edge-case tests, robust exception stacks and full memory discovery.
3. Completed bootstrap virtual memory permissions and W^X; add guard stacks and sparse RAM mappings.
4. Completed legacy interrupts, timer, cooperative threads and bootstrap preemption.
5. Completed initial Ring 3, syscall boundary, resident process lifecycle, restricted ELF loader and timer-driven userspace scheduling; next: general executable source and a persistent process manager.
6. Storage, filesystems, input, display and network drivers.

Keep this project separate from the current GhostKernel packages.
Production replacement will require a working userspace and driver
ecosystem; Linux applications will not run on this kernel automatically.

## Version 0.0.3 validation

All twelve BIOS/UEFI KVM cases passed: normal boot, invalid opcode, text write, constant-data write, NX instruction fetch and null read. The smoke runner checks the expected fault vector/error code, CR2 and target address, and verifies all six ISO digests. The allocator self-test is repeated after the protected page-table switch. These are single-vCPU guest tests, not physical hardware qualification. CI compiles and checks all kernel variants.

## Version 0.0.4 validation

The 8259 controller is remapped to vectors 32–47. A minimal assembly IRQ0
handler preserves RAX, increments a tick counter, acknowledges the PIC and
returns with IRETQ. IRQ7/15 spurious interrupt handling is provided but not
independently exercised. The PIT is programmed for a nominal 100 Hz rate.
The self-test receives eight ticks, masks IRQ0, uses PIT channel 2 as an
independent approximately 40 ms observation window with interrupts enabled,
checks that the tick counter stays unchanged, then unmasks IRQ0 and receives
eight more ticks. It checks final masks and IRQ0 in-service state. This is
a functional timer test, not a precise clock calibration. All twelve BIOS/UEFI
KVM boot and fault cases passed with the timer self-test enabled. No physical
hardware, APIC, scheduling or timer accuracy qualification is claimed.

## Version 0.0.5 validation

The single-CPU scheduler uses static thread slots and 16 KiB worker stacks.
It saves/restores the six SysV AMD64 callee-saved general-purpose registers
and RSP, using RET to resume a suspended call or start a new thread.
The bootstrap thread remains runnable; workers yield cooperatively.
Threads transition through READY, RUNNING and ZOMBIE, with explicit
bootstrap-side reaping, stack scrubbing and non-reused thread IDs.
Interrupts must be disabled during scheduling. The kernel is compiled
without floating-point/SIMD register use; no FPU context is saved.
Stack bounds and a bottom canary are checked, not guard-page isolation.
The boot self-test checks four workers over three ordered rounds,
independent local variables, all six callee-saved registers, explicit
and implicit exits, full capacity, invalid/live/stale handle rejection,
and slot reuse. All twelve BIOS/UEFI boot and fault cases passed with
the scheduler enabled. This is not preemptive multitasking or a
production threading subsystem.

## Version 0.0.6 validation

IRQ0 now saves all 15 non-RSP general-purpose registers and retains
the CPU interrupt frame on the interrupted thread's own stack. It
acknowledges the PIC before invoking the scheduler. The cooperative
context switch can suspend this interrupt path and IRETQ restores
the hardware frame when that thread resumes. Explicit yields preserve
the caller's interrupt-enable state; thread exit disables interrupts
before changing lifecycle state. Create, inspect and reap require IF
clear. The preemption test starts two non-yielding workers with distinct
sentinels in all 15 saved registers. Both must reach a closed rendezvous
gate, and bootstrap must regain control through IRQ0 before opening it.
Both probes verify their registers, return, terminate and are reaped.
Per-slot IRQ switch counters must be nonzero for both workers and
bootstrap. The legacy PIT supplies a nominal one-tick (10 ms) quantum;
this is not a measured latency or fairness guarantee. All twelve BIOS
and UEFI boot/fault cases passed with both scheduler tests enabled.
The demonstration disables preemption and masks IRQ0 afterward; the
normal kernel still halts after its boot tests. No FPU/SIMD context,
SMP, blocking/wakeup, user mode, priorities or interrupt-safe general
allocator are implemented. No physical hardware qualification.

## Version 0.0.7 validation

The GDT now includes Ring 3 code/data descriptors and a 64-bit TSS
with a dedicated 16 KiB RSP0 entry stack. The I/O bitmap is absent
(offset beyond TSS limit), so CPL3 code cannot use port I/O at IOPL 0.
A separate CR3 shares supervisor-only kernel mappings, including the
physical aliases, while exposing only a user RX code page and a user
RW/NX stack page separated by an unmapped guard page. IRETQ enters
CPL3; INT 0x80 is the sole DPL3 IDT gate. The syscall entry preserves
GPRs and validates the hardware frame and entry stack. The experimental
ABI uses RAX for syscall number/result, RDI for argument/status and RSI
for length. Calls are 0 (ping), 1 (sum at most 64 readable user bytes),
and 2 (exit); unknown calls return -38 and invalid ranges return -14.
Range checks reject kernel pointers, holes, overlong, cross-page and
overflowing requests. The fixed user program checks actual CS/SS RPL3,
stack contents and syscall results. Eight separate fault invocations
check exact vectors, error codes and CR2 where applicable: supervisor
read/write, user-code write, stack execute, CLI, port I/O, guard-page
read and unauthorized interrupt gate. Each fault abandons the user
invocation and returns to the saved kernel continuation; pages are
scrubbed and freed after restoring the supervisor CR3. All twelve
BIOS/UEFI boot/fault cases passed, including the earlier scheduler
and memory protection tests. This is a synchronous, single trusted
embedded test program with interrupts disabled during user execution,
not a general process loader or production isolation boundary. No
SYSCALL/SYSRET ABI, concurrent user processes, user preemption, FPU
state isolation, SMAP, dedicated double-fault stack, or hostile-code
security audit is provided. Hardware validation remains pending.

## Version 0.0.8 validation

Four resident PCB slots now track unique monotonic PIDs, READY/RUNNING/
EXITED/FAULTED states, syscall counts, exit status and exception details.
Each process owns four physical page-table pages, private RX code, RW/NX
stack and (for ELF programs) RW/NX data pages. The supervisor mappings
remain shared but inaccessible from CPL3. A separately assembled and
linked ELF64 ET_EXEC image is embedded as bytes and parsed at runtime.
The loader accepts a deliberately restricted format: exactly two aligned
PT_LOAD segments at fixed addresses, one RX and one RW, each at most
one page, with a valid entry point in file-backed executable bytes.
Header/segment bounds, permissions and overlap are checked before
allocation. BSS starts zeroed. No interpreter, dynamic linking, PIE or
relocations are supported. The new syscall 3 returns the current PID.
The boot test rejects 15 corrupted ELF header/segment fixtures and three
truncated sizes without allocating pages; loads four resident processes;
checks distinct CR3 roots, frames, PID results, initialized data and BSS;
checks that one process's writes do not change another's data; recovers
from a user CLI fault; rejects invalid lifecycle operations; and confirms
reaping, slot reuse and complete physical page accounting. All twelve
BIOS/UEFI regression cases passed. Execution remains synchronous and
user interrupts are disabled; there is no concurrent user scheduler,
filesystem-backed loader, general ELF compatibility or production security
guarantee. Only fixed trusted test executables are run.

## Version 0.0.9 validation

The separate Ring 3 dispatcher saves a 20-word CPU frame in each PCB
(15 general-purpose registers and hardware RIP, CS, RFLAGS, RSP, SS).
IRQ0 recognizes CPL3, acknowledges the PIC, saves that frame, marks
the process READY, and returns to a supervisor continuation. The
dispatcher restores the supervisor CR3 between slices, selects the
next READY process in round-robin order, installs its private CR3
and resumes the saved frame with IRETQ. Ring 0 timer handling and
the existing cooperative/synchronous tests remain separate.
Syscall 4 returns timer ticks; syscall 5 sleeps for 1–100 ticks
in scheduled mode (invalid or unsupported requests return -22).
SLEEPING tasks are not runnable until their tick deadline; if all
are asleep the supervisor idles with STI/HLT/CLI. Exit and user
faults terminate only the current invocation; reaping returns all
owned physical pages. The test runs two non-yielding clock-polling
ELF workers (each requires at least two IRQ preemptions), a sleeper
and a faulting process; then two sleepers exercise the all-blocked
idle path. It verifies register sentinels, private data, PID, sleep
elapsed ticks, fault status, lifecycle and page accounting. All twelve
BIOS/UEFI boot and fault regression cases passed. The larger PCB
required freestanding memset/memcpy/memmove routines; no hosted libc
is linked. Two malformed ELF fixture offsets were adjusted so they
remain invalid with the larger linked user program. The nominal
quantum remains one 100 Hz PIT tick; not calibrated wall-clock timing.
The dispatcher is a bounded boot-test batch, not a persistent general
process scheduler. There is no priority, general wait queue, IPC,
multicore, FPU/SIMD or per-process FS/GS context, filesystem-backed
loader or arbitrary hostile-code qualification. The normal kernel
still halts after self-tests; IRQ0 is masked afterward.

## Version 0.0.10 validation

Native IPC is implemented as one kernel-provisioned group. Explicit
member attachment installs a shared 4 KiB RW/NX page at 0x40006000;
nonmembers have no mapping and cannot use group syscalls. The
page remains group-owned until all members exit and the group is closed.
The two-entry FIFO queue transfers unsigned 32-bit scalar messages;
full sends and empty receives block on separate FIFO wait queues.
An owner-checked nonrecursive mutex rejects recursive locking (-35)
and nonowner unlock (-1). A counting semaphore starts at zero and
is capped at two; excess posts return -75. Syscalls 6–11 implement
send, receive, lock, unlock, semaphore wait and semaphore post.
Nonmembers return -13. Calls require scheduled user execution.
Waiters retain a saved syscall context in their PCB while BLOCKED;
wakeups supply RAX and mark READY. All group changes occur with
interrupts disabled on one CPU. Exit/fault detaches the member;
mutex owner death hands ownership to the next waiter with -130
(or reports it on the next acquisition if no waiter exists). This
is a simple owner-death notification, not full POSIX robust mutex
consistency or priority inheritance. The group is not a general
user-created IPC namespace or handle API.

The first boot batch runs a producer, semaphore waiter, consumer
and nonmember. It checks FIFO messages, full/empty queue blocking,
mutex contention and permission errors, serialized shared writes,
semaphore capacity and wakeup, and the nonmember's page fault. A
second batch faults a mutex owner while a waiter is blocked, checks
owner-death handoff and shared memory recovery, then closes the
group. Tests require matching block/wake counts and exact restored
physical page accounting. All twelve BIOS/UEFI VM regression cases
passed; test ISO hashes remained unchanged. No host changes were
made. Scope remains bounded boot batches, trusted test executables,
one CPU and one IPC group; no general timeout/cancellation, deadlock
recovery, arbitrary byte-message transfer, shared-memory discovery,
multiple mutexes/semaphores, SMP or hostile-code qualification.
The existing bounded dispatcher fails closed on a prolonged blocked
batch rather than providing a production deadlock policy.

## Version 0.0.11: VFS and RAMFS

The VFS dispatches namespace and file operations through a backend
operation table. Its initial RAMFS has a root directory, 15 additional
node slots, 512-byte file capacity and four descriptors per PCB.
Each descriptor has independent access flags and an offset. Absolute
paths are bounded to 63 bytes and canonical ASCII components to 30
bytes. Dot/dot-dot, empty components and non-directory traversal are
rejected. Files and directories can be created, opened, read, written,
listed and removed. Removal requires a closed file or empty closed
directory; this deliberately differs from POSIX unlink semantics.
Create is exclusive (flag 4); flags 1 and 2 permit read and write.
All writes beyond current length zero-fill the gap. No sparse disk
allocation is involved. The filesystem is volatile, single-backend,
single-CPU and globally accessible to the test processes.

Syscalls 12–20: open(path,len,flags), close(fd), read(fd,buf,len),
write(fd,buf,len), seek(fd,absolute_offset), mkdir(path,len),
readdir(fd,buf,32), remove(path,len), type(fd). Read/write transfer
at most 256 bytes per call; directory records are 32 bytes (type
1=file or 2=directory, then a NUL-terminated 31-byte name field).
User buffers must fit a single private mapped page. RX code can
be a source but not a destination; kernel, guard and unmapped
addresses are rejected. Directory cursor advancement and file offsets
are committed only after valid operations. All operations are bounded
and run with interrupts disabled. Exit and fault close descriptors
before PCB reclamation. No ownership/ACLs, mounts, links, rename,
file-backed exec, persistent data, cwd or standard POSIX compatibility
are provided.

The guest test builds nested directories, writes and reads file
contents, checks EOF and zero-filled gaps, tests malformed paths,
read-only buffers, oversized writes and descriptor exhaustion,
checks directory records and busy/nonempty removal errors, and
leaves descriptors open across normal exit and a deliberate user
fault. Two scheduled processes verify independent descriptor tables
and offsets. Final removal must restore an empty root and physical
page accounting. The earlier ELF mutation fixture now corrupts a
higher entry-address byte so it remains invalid as the test grows.

All twelve BIOS/UEFI boot and fault cases passed on a complete
rerun; all six test ISO checksums were unchanged. An earlier run
passed eleven cases but the final UEFI guest timed out before the
kernel banner. The cause of that firmware-stage timeout is not
established. No physical hardware validation is claimed.

## Version 0.0.12: native interactive shell

The ordinary boot image now starts a small supervisor-mode command shell
after the existing self-tests. COM1 input is polled; printable characters,
backspace, Ctrl+C line cancellation, CR/LF and a 127-character line limit
are supported. Output from files and userspace is sanitized to printable
ASCII and newlines. The shell is a trusted local monitor, not a Ring 3
login shell or remotely accessible terminal service. It runs with the
scheduler idle while awaiting input.

Commands:

    help
    uname
    pwd
    mem
    ls [/absolute/path]
    cat /absolute/path
    mkdir /absolute/path
    touch /absolute/path
    write /absolute/path text
    rm /absolute/path
    run /absolute/path [unsigned_numeric_argument]
    halt

RAMFS now supports 16 KiB per file (16 nodes including root); the existing
per-process descriptor limit and 256-byte user transfer limit remain.
The supervisor VFS API uses the same canonical path validation and backend
as user file syscalls. Shell write and touch exclusively create files;
they do not overwrite existing files. Boot populates /bin/hello (a
separately assembled and linked ELF64 executable), /tmp and /README.
Run reads the complete file through VFS into a bounded buffer and uses
the existing restricted ELF loader. It does not bypass the file or
invoke a built-in program. Syscall 21 writes up to 256 validated user
bytes to the sanitized serial console (RDI pointer, RSI length).
Foreground tasks use the existing Ring 3 timer resume path, with a
200-tick deadline, sleep support, fault handling and page reclamation.
The demonstration ELF normally prints a greeting and exits; numeric
arguments 1 and 2 deliberately exercise user fault and timeout recovery.
The deadline is nominally two seconds of PIT ticks, not a calibrated
wall-clock guarantee.

Validation:

    make check
    bash smoke.sh
    python3 -B shell_smoke.py

All twelve BIOS/UEFI boot and fault regressions passed. The separate
interactive test drives the ordinary ISO with 28 commands plus halt
in each firmware mode. It checks shell input editing, file operations,
directory listings, malformed paths and ELF rejection, successful
ELF execution twice, user fault recovery, non-yielding task timeout,
page accounting, removal of the executable (subsequent run must fail),
overlong input rejection and return to the prompt. All seven ISO
checksums remained unchanged within their respective runs. No host
storage or network is attached to the guests.

Limitations: no persistent storage, shell quoting, cwd navigation,
pipes, redirection, job control, process spawn syscall, generic argc/argv,
user-mode shell, terminal device filesystem or arbitrary executable
compatibility. The local monitor is not an authenticated environment,
and arbitrary hostile ELF execution is not security-qualified. No
physical hardware validation has been performed.


## Version 0.0.13: PCI, VirtIO block and GhostFS

The supervisor monitor enumerates PCI functions through configuration
mechanism 1 (ports CF8/CFC). It accepts exactly one legacy/transitional
VirtIO block function (vendor 1af4, device 1001, I/O BAR0). The initial
driver uses one split virtqueue, identity-mapped static DMA buffers and
bounded polling. The block API supports capacity queries, bounded 512-byte
sector reads/writes and negotiated FLUSH. Writes are unavailable without
FLUSH or when the device advertises read-only. Modern-only VirtIO, PCIe
ECAM, MSI/MSI-X, DMA isolation, hotplug, asynchronous requests and real
hardware qualification are not implemented.

GhostFS v1 is an experimental persistent snapshot format for the RAMFS
namespace, not an ext4/FAT implementation or a general block allocator.
Only an explicitly prepared volume with the exact 512-byte signature
sector is accepted. There is no in-kernel formatting command, and
unrecognized volumes are never written. Two alternating 521-sector slots
store a commit header followed by a 520-sector payload. Each payload
contains 16 fixed-size node records, including directory metadata and
16 KiB file data. Import validates payload CRC32, padding, file sizes,
canonical names, parent links, duplicate sibling names and tree reachability
before changing RAMFS. The highest valid generation is restored; damaged
newer payloads fall back to an older valid generation. If no valid
generation exists and headers are nonblank, the volume is refused.

The explicit sync command invalidates the target commit header, flushes,
writes the complete payload, flushes, writes its new generation/CRC header,
then flushes again. Files changed after the last successful sync are not
saved. Halt does not implicitly sync. This is a bounded two-generation
snapshot scheme, not a production crash-consistency or security guarantee:
the generation field itself is not checksummed, sector atomicity is not
guaranteed, and physical power-loss behavior has not been tested.

### Run with a new disposable disk image

    cd kernel/independent
    make iso
    python3 -B mkghostdisk.py build/demo-storage.raw
    qemu-system-x86_64 -machine q35 -accel kvm -m 128       -cdrom build/ghost-native.iso -boot d -display none       -serial stdio -monitor none -nic none       -drive if=none,id=ghostdisk,format=raw,file=build/demo-storage.raw       -device virtio-blk-pci,drive=ghostdisk,disable-modern=on

The image creation utility exclusively creates a new 2 MiB regular image
file; it refuses existing paths. Do not attach physical block devices.
At the guest prompt:

    disk
    write /tmp/note saved-by-ghostos
    sync
    halt

Exit QEMU, then run the same QEMU command with the same existing image
(skip image creation). The new boot restores the filesystem:

    cat /tmp/note
    disk
    run /bin/hello

No disk is needed for normal RAM-only operation. Use disk to inspect the
discovered device count, capacity, generation and write availability.

### Storage acceptance

    python3 -B storage_smoke.py

Six scenarios per firmware mode passed in fresh disposable guests:
two committed generations, reboot recovery with ELF execution and
unsaved changes excluded, read-only mount, fallback after corruption
of the newest payload, refusal when both payloads are damaged, and
refusal of a foreign disk. The latter checks, read-only mounts and
read-only recovery boots verify that image hashes remain unchanged.
The ISO checksum also remained unchanged throughout the storage test.
All tests use QEMU and private regular image files, never physical disks.

The complete twelve-case boot/fault regression and both no-disk
interactive shell regressions (30 commands plus halt each) also passed,
with unchanged test-image hashes. The clean freestanding build passed.


## Version 0.0.14: hardware abstraction and console input

The x86 port-I/O helpers in hal.h provide shared 8/16/32-bit I/O,
an I/O wait, memory barrier and a short interrupt window. PCI mechanism
1 enumeration now builds a bounded inventory (128 functions), records
class codes and supports a registry of eight vendor/device driver
descriptors. Binding requires exactly one matching unbound device;
the VirtIO block driver uses this framework. The devices command
reports discovered functions, successful driver bindings, PS/2
availability, keyboard interrupt/drop counts and VGA text availability.

The first i8042 port is initialized with bounded controller waits,
keyboard command acknowledgements, set-2 scan codes and controller
translation to set 1. IRQ1 is routed to IDT vector 33. Its assembly
entry preserves the complete general-purpose interrupt context, calls
the decoder and acknowledges the master PIC. A 256-byte ring (255
usable entries) buffers ASCII input; full buffers drop and count new
characters. The decoder handles US QWERTY letters, numbers, punctuation,
Shift, Caps Lock, Ctrl, Enter and Backspace, ignores unsupported extended
keys and skips the Pause sequence. A deterministic boot test exercises
decoding, modifiers, release events, queue capacity and overflow.
Timer mask changes preserve the keyboard interrupt bit.

Console output is mirrored to serial and, when available, the firmware
configured color VGA text aperture at physical 0xb8000. The driver
checks PCI VGA class, text-mode registers and display start address,
writes 80x25 cells, scrolls and updates the hardware cursor. No video
mode programming is performed. UEFI GOP graphics is not supported;
serial remains available in graphics mode and headless guests.

The shell reads the IRQ-produced keyboard queue alongside polled COM1
input. It enables maskable interrupts only briefly while waiting for
input (or while running a scheduled user task); the serial wait is
still a busy poll, not an interrupt-driven UART or a sleeping console.
The shell's existing line editor accepts both sources.

### Interactive test with a VGA adapter

    cd kernel/independent
    make iso
    qemu-system-x86_64 -machine q35 -accel kvm -m 128       -cdrom build/ghost-native.iso -boot d       -vga std -serial stdio -monitor none -nic none

Type commands in the guest VGA window or the serial terminal. The
devices command reports available hardware. This assumes a graphical
host session and BIOS text mode. Do not attach physical disks.

### Validation

    make check
    bash smoke.sh
    python3 -B shell_smoke.py
    python3 -B storage_smoke.py
    python3 -B hardware_smoke.py

Hardware acceptance uses QMP key injection into the emulated PS/2
controller, not serial command injection for the keyboard path. Both
BIOS and UEFI guests successfully executed keyboard commands, editing,
Ctrl+C cancellation, shifted input, file operations and a Ring 3
ELF. Each recorded 161 additional IRQ1 entries and zero drops.
Serial input worked after foreground execution. BIOS physical VGA
text-memory readback contained shell commands and their output. UEFI
was in graphics mode and correctly used serial fallback. The test
does not qualify actual display rendering, real PS/2 hardware, USB
HID, ACPI, APIC/IOAPIC, PCI hotplug, modern PCIe enumeration, or an
interrupt-driven serial port. No physical hardware was modified.

All twelve boot/fault regressions, both serial-shell regressions and
all twelve storage regressions passed with unchanged test-image hashes.
Storage acceptance also checks successful registration of the VirtIO
PCI driver. The clean freestanding build passed.


## Version 0.0.15: framebuffer graphics and desktop foundation

A separate graphical ISO requests a 32-bit 800x600 linear framebuffer
from GRUB through an optional Multiboot2 framebuffer header tag. The
ordinary ISO retains its existing boot configuration; serial and
firmware VGA text are still available when RGB graphics is unavailable.
The RGB framebuffer tag must describe distinct 8-bit color channels,
32-bit pixels, a bounded pitch and dimensions, and a physical aperture
above the first GiB and below 4 GiB. The mapping is limited to 8 MiB,
using supervisor-only writable, NX, cache-disabled pages at a separate
virtual window (0x80000000). User address spaces share the supervisor
mapping for kernel console syscalls, not direct user access.

The initial 2D renderer provides pitch-aware RGB pixel fills, clipped
rectangles and a built-in 5x7 bitmap alphabet/digit font with a small
punctuation set. It mirrors console output with text wrapping, scrolling
and backspace. Lowercase is displayed as uppercase; unsupported glyphs
are boxed. The desktop command draws a dark purple panel, title bar,
status area, pointer and a clickable toggle button. Escape, Q or Ctrl+C
returns to the shell. This is a kernel-mode demonstration, not a
compositor or application window manager.

The second i8042 port is configured after keyboard initialization.
IRQ12 is routed through the slave PIC and cascade, with both controllers
acknowledged. The shared PS/2 drain demultiplexes keyboard and auxiliary
bytes. The mouse decoder handles synchronized three-byte packets,
signed relative movement, bounds clamping, and three button bits;
overflow packets are discarded. A boot decoder test checks movement,
resynchronization, overflow and clamping. Timer mask transitions
preserve the mouse IRQ configuration. The graphical desktop polls
the latest mouse state, not a complete event queue; fast button
transitions may be coalesced. Console polling and full-screen redraws
are intentionally simple and not performance-qualified.

### Try the graphical ISO

    cd kernel/independent
    make graphics-iso
    qemu-system-x86_64 -machine q35 -accel kvm -m 128       -cdrom build/ghost-graphics.iso -boot d       -vga std -serial stdio -monitor none -nic none

In the guest, type devices, then desktop. Click the center button and
move the mouse. Press Escape to return to the shell. This needs a
graphical host session; use a disposable guest, not a physical install.

### Graphics acceptance

    python3 -B graphics_smoke.py

The ordinary graphical ISO was tested with emulated VGA and PS/2
hardware under both BIOS and UEFI. QMP screen captures were inspected
for exact background/button colors, bitmap glyph pixels, cursor
position and movement, and the button's changed color after actual
mouse input. Six additional IRQ12 entries were observed per guest.
Both returned to the console via keyboard Escape and executed a Ring 3
ELF with framebuffer console output. The first test sampled the screen
before the redraw completed; bounded pixel polling fixed the test
timing and both modes passed. The graphical ISO hash remained unchanged
during the accepted run.

Limitations: no hardware mode-setting, GPU acceleration, double
buffering, general graphics syscalls, window management, USB HID,
display hotplug, arbitrary font support, or physical hardware testing.
The framebuffer aperture is trusted bootloader metadata and is not
a general-purpose MMIO mapping API. Graphics are experimental and do
not yet replace the Linux desktop.

All twelve boot/fault regression guests, both serial shell guests,
both text-console/keyboard guests and all twelve storage guests
passed. Clean builds of both kernel variants and the graphical ISO
passed.


## Version 0.0.16: native window manager and compositor

The graphical ISO's desktop command now opens two overlapping
kernel-owned windows, System Status and Settings. A bounded 8 MiB
off-screen surface stores composited pixels in native color format.
Each desktop update draws background, windows in back-to-front order,
the status bar and the cursor before copying the complete image to
the pitch-aware framebuffer. This is software double buffering, not
hardware page flipping, vsync or a tear-free presentation guarantee.
The graphical terminal still renders directly.

The window manager implements topmost hit testing, raising and focus
indication, title-bar mouse capture and dragging constrained to the
desktop work area. Tab cycles focus and Space toggles the focused
window's state. Widgets include a checkbox, click-adjustable slider,
and buttons. Widget state belongs to the kernel demo, not external
applications. The PS/2 decoder now queues complete mouse states in
a 64-entry FIFO (63 usable entries), including button transitions,
while retaining the most recent position. Overflow increments a
drop counter; the desktop discards stale events and cancels active
drag capture on resynchronization. IRQs remain disabled during
queue consumption and composition on the single CPU.

The boot self-tests check FIFO ordering, overflow, focus, z-order,
drag clamping, release, widget state and resynchronization.
The graphical acceptance runner injects actual PS/2 mouse and
keyboard events and checks QEMU screenshot pixels for overlapping
window order, focus colors, dragging, restored background,
checkbox and slider changes, button action and keyboard toggling.
Both BIOS and UEFI passed with 36 additional IRQ12 entries and
zero mouse-event drops, and returned to the shell to execute an ELF.

Use make graphics-iso and the existing graphical QEMU command, then
type desktop. Click an exposed window to raise it, drag its title
bar, use the Settings widgets, or press Tab and Space. Escape exits.
The devices command reports the mouse-event drop count.

Limitations: exactly two built-in windows; no dynamic application
windows, resize/minimize/close protocol, per-client surfaces, GUI
syscalls, userspace event routing, GPU acceleration, dirty rectangles,
or physical hardware validation. Keyboard events use the existing
console FIFO; there is no unified timestamped keyboard/mouse stream.
The desktop polls and redraws the full frame; input latency and
frame rate are not benchmarked.

All twelve boot/fault cases, both graphical desktop cases, both
keyboard/VGA cases, both serial-shell cases and all twelve storage
cases passed. The first UEFI serial-shell guest timed out before the
kernel banner; the complete serial-shell rerun passed. The cause of
that pre-kernel timeout is unestablished. Clean native and graphical
builds passed. No physical storage or installed-system changes were made.


## Version 0.0.17: Ring 3 graphical applications

The graphical boot image provisions a separately compiled freestanding C
ELF at /bin/gui when possible (existing files are not overwritten).
The shell's gui command loads that file through VFS and starts two
independent Ring 3 processes, each with its own PCB and address space.
The graphical session admits only those processes to the GUI API.
They run in timer-preemptible slices, use sleep when awaiting events,
and are reaped independently after exit or fault. Escape or Ctrl+C
terminates remaining session processes and returns to the shell.
The original desktop command retains the two kernel-owned demo windows.

Four dynamic window slots are available (80–320 by 48–200 content pixels).
Positive, non-reused handles identify windows; the kernel checks ownership
against the current PID. Each window owns separate kernel-resident staged
and presented RGB surfaces. Clients submit bounded drawing commands, never
receive framebuffer or surface pointers, and explicitly present completed
updates. The supervisor compositor copies presented surfaces into its
software back buffer. Window frames, focus, stacking, title-bar dragging
and close buttons are handled by the kernel. Each window has a 16-entry
event ring (15 usable). The focused window receives keyboard and content
pointer events; focus transitions and close requests are queued. Overflow
causes the next event read to return a resynchronization record and
discard stale events; mouse-queue overflow cancels title-bar capture.
Window removal scrubs metadata and surfaces, invalidates its handle,
and restores focus. All owned windows are removed on process termination.

The experimental int 0x80 GUI ABI uses RAX for number/result and RDI,
RSI, RDX for arguments. The structures are declared in gui.h.

| ID | Call | Arguments |
| --- | --- | --- |
| 22 | GUI_CREATE | width, height, pointer to 16 printable title bytes |
| 23 | GUI_FILL | handle, pointer to gui_rect (x,y,w,h,rgb) |
| 24 | GUI_PRESENT | handle |
| 25 | GUI_EVENT | handle, writable pointer to gui_event |
| 26 | GUI_DESTROY | handle |
| 27 | GUI_TEXT | handle, pointer to gui_text (x,y,rgb,24-byte text) |

GUI_EVENT returns 1 for a record, 0 if empty. Records are four uint32_t
fields (type,x,y,value). Types: focus=1 (value 0/1), pointer=2 (client
coordinates, button mask), key=3 (ASCII byte), close=4, resync=5
(current focus flag). All structures must fit one mapped private page;
the API rejects kernel addresses, read-only output pages, invalid sizes,
out-of-bounds drawing, foreign handles and stale handles. RGB values are
0xRRGGBB. Font rendering uses the existing bitmap glyphs.

### Run

Build the graphical ISO and launch it as in the preceding section.
At the shell type gui. The two demo clients draw different colors.
Click content or press A to toggle the focused client's color; Tab
switches focus. S stages a small update and P presents it. Drag title
bars, click X in a title bar (or press X) to request orderly close.
F deliberately causes a Ring 3 privilege fault in the focused demo
client. Escape cancels the session. The original shell remains usable.

### Validation and limitations

The boot self-test checks handle lifetime, window bounds, stacking,
focus, queue overflow and drag cancellation. The GUI ELF validates
invalid pointer/geometry rejection, foreign present/destroy/event
denial, and stale-handle rejection. Graphics acceptance verifies two
distinct visible clients, staged-versus-presented pixels, keyboard and
mouse routing, movement, close, fault containment, relaunch and session
cancellation with exact free-page accounting.

The initial demo assumed handle allocation followed process launch
order; a second-session regression exposed that assumption. The demo
now waits for an adjacent peer handle rather than assuming its creation
order, and delays the second demo startup to stabilize presentation.
The first revised UEFI guest timed out before kernel initialization.

This is a bounded kernel GUI service, not a general desktop server:
one two-client session, four total window slots, static supervisor
surface storage, poll-based events, cooperative close requests,
no arbitrary application launcher, resize, minimize, transparency,
shared user-mapped surfaces, clipboard, IPC GUI protocol, or production
security qualification. Window-client event queue overflow is lossy.
The demo uses a specific executable twice, not a general GUI toolkit.
Physical hardware is untested.

The corrected full graphical rerun passed in both firmware modes,
including relaunch and staged-versus-presented pixel checks.
All twelve kernel boot/fault cases, both serial-shell cases, both
keyboard/VGA cases and all twelve storage cases passed. Both clean
kernel builds and graphical ISO generation passed. No host OS or
physical storage changes were made.


## Version 0.0.18: userspace toolkit and workspace

The graphical ISO provisions three new independently linked freestanding
ELF applications, /bin/desk, /bin/files and /bin/editor, in addition
to /bin/gui. Existing files on a restored volume are not overwritten.
All three link toolkit.c and a minimal assembly entry point, providing
syscall wrappers, windows, rectangle fills, bitmap labels, buttons,
click hit testing, event polling, file open and application launch.
There is no hosted C library. The existing desktop and gui commands
remain available; workspace opens the new userspace desktop shell.

The workspace launcher starts the file manager or editor through syscall
28. The kernel grants launch privileges only to the desktop shell and
file manager processes: the desktop can launch either app, the file
manager can launch only the editor, and the editor cannot launch apps.
Only fixed application IDs and ELF paths are accepted. The request
is copied and validated while the user CR3 is active; ELF loading and
process allocation occur after restoring the supervisor CR3. The saved
return register receives a PID or negative errno. Editor launch arguments
are copied into the child's private stack page, not shared as parent
pointers. The session supports one instance per workspace app and uses
the existing four PCB and four window limits. These are role checks
inside the experimental session, not filesystem permissions or a
signed executable trust policy.

The file manager reads directory records from VFS (root and nested
directories), displays five entries per page, and offers Up, Next,
Refresh and file selection via mouse or keyboard. File selections
under /tmp can launch the editor; other paths are rejected by the
launcher. The editor can open or create a file under /tmp, display
and append printable ASCII/newlines, delete the last character, and
save via Ctrl+S or a button. It rejects files larger than 160 bytes
or containing nontext bytes. Its view is a bounded seven-line preview,
not a scrolling document or a cursor-based editing engine. Closing
a modified editor requests saving first; Escape cancels the whole
session and discards unsaved changes.

Syscall 29 replaces the contents of a writable file descriptor with
up to 256 validated user bytes. It copies input before mutation,
updates the file length and scrubs old trailing bytes. A successful
save is to RAMFS; use sync in the shell with a prepared GhostFS disk
to commit it to storage. This change retains the existing disk format.

### Try the workspace

    make graphics-iso

Boot the graphical ISO with the QEMU command from the preceding
sections, then type workspace. Choose File Manager or Text Editor.
The desktop supports keys 1/2; the file manager supports U (up),
N (next page), R (refresh), and 1–5 (open visible row). The editor
accepts text, Backspace, Enter and Ctrl+S. Tab cycles window focus;
the mouse can move or close windows. Escape returns to the shell.

### Scope

This is a small bounded workspace, not a full-featured desktop.
There is no general arbitrary-app launcher, filesystem ownership,
process authentication, text selection, clipboard, document scrolling,
file rename/copy/move UI, undo history, GUI settings persistence or
physical hardware qualification. Existing RAMFS limits (16 nodes,
16 KiB per file) remain. The kernel retains its separate serial shell,
kernel-owned desktop demonstration, and two-client GUI test session.

The graphical test exercises launcher clicks, directory navigation
including a nested folder and parent traversal, editor launch from
a selected file, editing a longer file to shorter contents, saving,
closing, reopening, cancellation, and exact VFS readback and page
accounting. During development two test assumptions were corrected:
a pixel outside a button and a nondeterministic ordering of child and
parent serial log messages. The initial corrected BIOS test passed;
an initial UEFI boot timed out before reaching the kernel banner.

The complete graphical rerun passed in BIOS and UEFI. All twelve
kernel boot/fault cases, both serial shell cases, both keyboard/VGA
cases, and all twelve storage cases passed. Both clean kernel
builds and graphical ISO generation passed. No host OS or physical
storage changes were made.


## Version 0.0.19: native Ethernet and IPv4 networking

The native network device interface exposes a MAC address, transmit
and receive operations. A single legacy/transitional VirtIO network
PCI function (vendor 1af4, device 1000) is registered via the existing
PCI driver framework. It negotiates only the MAC feature and uses
the ten-byte legacy network header, separate receive/transmit split
virtqueues, eight posted receive buffers and one synchronous transmit
buffer. Queue completion polling, bounded transmit waits, buffer
recycling, descriptor ID/length checks and DMA barriers are implemented.
No offloads, merged receive buffers, modern MMIO/PCI transport, or
interrupt-driven network delivery are used.

The initial network stack implements Ethernet II, ARP requests and
replies, IPv4 header checksums and lengths, ICMP echo and UDP
datagrams with pseudo-header checksums. It rejects invalid destination
addresses, nonunicast source MACs, malformed headers, unsupported
protocols, IPv4 options/fragments and invalid transport checksums.
IPv4 UDP's optional zero checksum is accepted. Outgoing frames use
software checksums and Ethernet minimum-frame padding. The configured
guest address is 10.0.2.15/24 and its only supported peer is
10.0.2.2. ARP replies are accepted during an outstanding request for
that peer, with matching target and link-layer addresses; there is
one cached mapping, not cryptographic peer authentication. The cache
lifetime uses PIT ticks (which are not continuously running). The
stack is single-CPU and uses bounded polling, not concurrent sockets.

Shell commands:

    net
    ping
    udp ghost-udp

net shows driver availability, fixed IPv4 configuration and frame
counters. ping sends one ICMP echo request to the fixed peer. udp
sends a single nonempty token (up to 96 ASCII bytes) to peer port
9000 and expects an identical payload returned to guest port 40000.
The guest also answers bounded incoming ICMP echo requests and UDP
echo requests on port 9001 from the configured peer while polling
at the shell prompt. ARP and response waits are bounded to 100 PIT
ticks each. No NIC is required for normal shell/desktop operation.

### Isolated acceptance

    cd kernel/independent
    python3 -B network_smoke.py

The runner attaches one emulated legacy VirtIO NIC to a private QEMU
socket backend connected to a host listener bound only to 127.0.0.1.
The test peer constructs and validates actual Ethernet frames;
there is no bridge, TAP, forwarding, external host or Internet traffic.
Both BIOS and UEFI passed the ARP no-response timeout, ARP resolution,
bidirectional ICMP/UDP, checksum checks, wrong-target ARP rejection,
bad ICMP/UDP/IPv4 checksums, fragmented/truncated packet rejection
and 270 sequential UDP echo exchanges exercising virtqueue ring
reuse. The test verifies no response to rejected frames and the
unchanged ISO hash. The boot checksum test validates odd-length
Internet checksums, IPv4 checksum round trips and the UDP pseudo-header.

The experimental network service is not intended for connection to
an untrusted network: no DHCP, DNS, TCP, IPv6, routing, socket ABI,
userspace network permissions, firewall, NIC interrupts, IOMMU,
physical hardware testing, general network interoperability or
production security qualification. Traffic is polled only at the
shell and during network commands, not while the graphical desktop
or arbitrary foreground programs are running. No external network
connection is necessary to reproduce the tests.

All 32 final VM cases passed: two network, twelve boot/fault, two
serial shell, two keyboard/VGA, twelve storage, and two graphics
cases. Both clean builds and graphical ISO generation passed.
The first graphical run exposed a serial-log ordering assumption;
the ownership and readiness messages were all present but not in
the assumed order. The corrected graphical rerun passed in BIOS
and UEFI. No physical network, storage or installed-system changes
were made.


## Version 0.0.20: socket API and bounded network clients

The supervisor shell now supports dhcp, dns, http, and socket. The
network stack remains intentionally limited to an isolated virtual
lab, with the peer/server fixed at 10.0.2.2. No Linux networking
runtime is used.

DHCP sends broadcast DISCOVER and REQUEST messages with BOOTP fields
and DHCP options, checks transaction ID, client MAC, server identifier,
message type, subnet mask and offered address, then applies the address
only after a matching ACK. The supported lease is a nonreserved host
address in 10.0.2.0/24 other than the fixed server. Failure preserves
the previous address. ARP is invalidated on successful configuration.
There is no lease renewal, expiry, router negotiation, address conflict
detection or general DHCP server selection. The transaction counter is
not cryptographically random. DNS queries the fixed server on UDP 53
for ghost.test; it checks transaction ID, question, flags and a single
compressed-name A record. There is no recursive resolver, arbitrary
hostname input, CNAME, TCP fallback or DNSSEC.

HTTP opens one outbound TCP connection to 10.0.2.2:80, checks transport
checksums and the connection tuple, completes the SYN/SYN-ACK/ACK
handshake (one bounded SYN retry), sends a fixed HTTP/1.0 GET request,
accepts in-order response bytes up to 512, acknowledges received data,
rejects out-of-order bytes and completes the peer and local FIN exchange.
The client recognizes reset/failure/timeouts. The HTTP command prints a
bounded response beginning with HTTP/1.; it does not fully parse status,
headers or content-length, and it always connects to the configured
peer regardless of the DNS answer. No HTTPS/TLS, general TCP socket API,
data retransmission, congestion control, receive reassembly, window
negotiation, TIME_WAIT or TCP server support is claimed.

The new experimental Ring 3 socket ABI uses int 0x80 with RAX for the
number/result and RDI/RSI/RDX for arguments.

| ID | Call | Arguments |
| --- | --- | --- |
| 30 | UDP open | none |
| 31 | UDP send | handle, readable buffer, length |
| 32 | UDP receive | handle, writable buffer, capacity |
| 33 | UDP close | handle |

There are four global socket slots and one queued datagram per slot.
Only the fixed peer's port 9000 is supported. Payloads are limited to
96 bytes. Socket handles and source ports are not reused during the
first 1000 allocations in a boot; further allocation fails. PID
ownership and explicit supervisor-granted network capability are
checked on every call; normal applications lack the capability.
Invalid user buffers are rejected, unavailable network returns -19,
empty receive/unresolved ARP returns -11, too-small receive buffer
returns -90, foreign handles return -13 and stale handles return -9.
Application exit/fault and supervisor cancellation reclaim sockets.
The socket command explicitly grants the capability to /bin/hello
argument 3 for the native UDP demo. Argument 4 with ordinary run
tests capability denial. The permission model is a small kernel
resource boundary, not a general network sandbox or firewall.

### Verification

    cd kernel/independent
    python3 -B network_smoke.py

Both BIOS and UEFI passed the original Ethernet/ARP/ICMP/UDP tests
including 270 sequential echo exchanges. The expanded test performs
DHCP DORA with an actual address change from 10.0.2.15 to 10.0.2.16,
rejects a mismatched DHCP transaction, verifies DNS A resolution and
transaction validation, five Ring 3 UDP socket runs with automatic
cleanup and capability denial, TCP SYN retry and wrong ACK rejection,
a split HTTP response, out-of-order data rejection, FIN closure,
reset rejection, and DHCP timeout preserving the configured address.
The boot self-test exercises socket table capacity, ownership, stale
handles and cleanup. All network traffic uses a private loopback QEMU
socket link, not the physical network or the Internet. The initial
DHCP test fixture used overescaped byte literals; that test-runner
mistake was corrected before successful retesting.

The stack is polled and single-CPU. These are bounded protocol
implementations and demonstration clients rather than a complete
RFC-conformant Internet stack. Network access remains explicitly
opt-in in the VM. Physical NICs, arbitrary hostile network traffic,
public Internet access and production reliability are unverified.

All 32 final VM cases passed (two network, twelve boot/fault, two
serial shell, two keyboard/VGA, twelve storage and two graphics).
Both clean kernel builds and graphical ISO generation passed.
No host network, physical storage or installed-system changes were made.


## Version 0.0.21: firewall and process-owned TCP streams

The firewall applies an explicit default-deny policy at the validated
IPv4 receive boundary and at the generated Ethernet transmit boundary.
ARP is limited to the configured peer; unsolicited ARP replies and
MAC changes while an entry is known are rejected. DHCP is permitted
only during configuration, and DNS, ICMP and supervisor UDP responses
only during the matching transaction. UDP socket replies require a
live owner, matching port and outstanding send. TCP requires a live
connection tuple; the stream API allows only the configured peer
10.0.2.2 on TCP ports 80 and 8080. Unsolicited ICMP and UDP echo
services are disabled at boot. The trusted shell can enable or disable
them explicitly. Filter counters distinguish policy rejections from
protocol validation failures, although malformed packets rejected
earlier need not increment the policy counter.

    firewall
    firewall echo-on
    firewall echo-off
    tcp
    tcp fault
    tcp timeout

The last two TCP commands are deliberate local resource-cleanup tests.
The supervisor grants separate UDP and TCP capabilities to the explicit
socket and tcp commands. Normal applications receive neither. All
socket operations validate ownership and user buffers. The two socket
types share four simultaneous slots and 1000 monotonically allocated
handles per boot. Process exit, fault or foreground cancellation
reclaims every owned socket. UDP has one outstanding datagram and one
queued reply. TCP streams are independent connection records with
512-byte receive storage and one outstanding 96-byte send segment.

New int 0x80 syscalls (RAX number/result, RDI/RSI/RDX arguments):

| ID | Operation | Arguments |
| --- | --- | --- |
| 34 | TCP open | none |
| 35 | TCP connect | handle, allowed remote port |
| 36 | TCP send | handle, readable pointer, length (1–96) |
| 37 | TCP receive | handle, writable pointer, capacity (1–96) |
| 38 | TCP shutdown | handle |
| 39 | TCP close | handle |

Connect and shutdown return -11 while pending, then zero on success.
Send returns the accepted byte count, not a remote-delivery guarantee.
Receive returns available stream bytes (possibly fewer than requested),
-11 when empty, and zero after peer FIN and buffer drain. An error or
reset returns -104; disallowed port or capability/ownership returns
-13, invalid buffer -14, invalid handle -9, and resource exhaustion
-28. Close releases the local slot immediately; use shutdown first
for graceful closure. The TCP client supports a SYN handshake,
sequence/ACK validation, bounded receive window, partial reads,
one outstanding data segment with up to two retransmissions,
FIN exchange and reset handling. Retransmission is driven by
application socket polling and PIT ticks, not a background timer.
The HTTP client retains its separate bounded connection.

### Security acceptance

    python3 -B network_smoke.py

The loopback-only test peer verifies the existing ARP/ICMP/UDP,
DHCP/DNS/HTTP and malformed-packet tests, default-deny echo and closed
ports, explicit echo enable/disable, unsupported protocol rejection,
stale UDP and unsolicited/truncated TCP, source MAC mismatch,
forbidden outbound port, five native TCP sessions on port 8080,
lost data segment retransmission, segmented reception with three-byte
reads, EOF, FIN closure, stale handles and page accounting.
The fault and timeout cases allocate all four stream slots, verify
capacity rejection and terminate before close; subsequent native
TCP sessions prove slot reclamation. Boot tests also check mixed
UDP/TCP quota and cross-PID ownership.

This is a reusable outbound stream API within a bounded lab network,
not a complete general-purpose Internet TCP implementation. There
is no listen/accept, arbitrary destination IP, configurable ruleset,
connection tracking for routed traffic, full TCP options negotiation,
congestion control, TIME_WAIT, asynchronous network service, TLS,
cryptographic peer authentication or production firewall qualification.
Capabilities are supervisor-granted, not an executable signing policy.
ARP identity is not cryptographically verified. Testing uses only
disposable QEMU guests connected to a host loopback listener.

Both firmware network-security cases passed. All twelve boot/fault
cases, both shell, both keyboard/VGA, twelve storage and two graphics
cases passed on the final accepted runs (32 cases total). Clean builds
and graphical ISO generation passed. Two initial UEFI NX guests timed
out before the kernel banner. A separately rebuilt clean NX image
passed the exact page-fault assertion, and regenerating the standard
fault images was followed by a successful complete boot regression.
The cause of the earlier pre-kernel timeouts is not established.
No physical network, disks or installed-system configuration were changed.


## Version 0.0.22: native USB xHCI and boot HID

The first USB host controller driver is intentionally restricted to the
QEMU xHCI model (PCI 1b36:000d, class 0c0330), registered through the
native PCI driver framework. It measures the 64-bit BAR with decoding
and bus mastering disabled, restores the original BAR, validates the
aperture and maps a dedicated supervisor-only NX, cache-disabled MMIO
window at 0xc0000000. It declines firmware-owned legacy controllers,
unsupported scratchpad requirements, invalid register ranges and
unusable port/controller configurations. No physical USB controller
takeover is attempted.

The driver resets the controller, initializes the device-context base
array, command ring, event-ring segment table and event dequeue pointer,
and starts the controller. It uses aligned low-memory DMA storage,
cycle-bit producer/consumer accounting, link TRBs, bounded completion
waits, completion pointer/slot/endpoint validation and polling (no xHCI
interrupts). It handles up to four directly connected low/full/high
speed devices examined at boot. Port resets, slot enable, device
addressing, EP0 packet-size evaluation, exact-length device/configuration
descriptor transfers, configuration selection, endpoint configuration
and HID SET_PROTOCOL are implemented. Unsupported configurations are
ignored and their slots disabled; malformed controller events or
transfer errors stop the controller and disable PCI bus mastering.

The bounded USB descriptor parser requires a single boot-HID interface
and interrupt-IN endpoint; it rejects inconsistent lengths, invalid
endpoint directions, unsupported protocols, alternate interfaces and
out-of-range packet sizes. A USB keyboard translates boot reports to
the existing ASCII keyboard queue, handles Shift, Ctrl, Caps Lock,
key release and duplicate reports, and ignores rollover reports.
The USB mouse publishes relative movement and button state into the
existing bounded graphical mouse queue. Only one keyboard and one
mouse are accepted. While active, the corresponding USB device takes
precedence over PS/2 input. Disconnect releases input ownership and
restores PS/2 handling without reusing DMA buffers. Newly connected
devices are not enumerated until the next boot.

The shell and graphical session poll USB completions as part of the
existing console input loop. USB input is not serviced continuously
while arbitrary foreground applications or network commands run.
Serial remains available regardless of USB presence.

### Try USB input

    cd kernel/independent
    make graphics-iso
    qemu-system-x86_64 -machine q35 -accel kvm -m 128 \
      -cdrom build/ghost-graphics.iso -boot d \
      -vga std -serial stdio -monitor none -nic none \
      -device qemu-xhci,id=xhci \
      -device usb-kbd,bus=xhci.0,port=1 \
      -device usb-mouse,bus=xhci.0,port=2

At the prompt, usb displays controller status, enumerated/ignored
device counts, active HID devices, transfer/report counts and errors.
Use desktop or workspace to interact with the graphical desktop.

### Acceptance

    python3 -B usb_smoke.py

Both BIOS and UEFI guests passed USB keyboard and mouse enumeration,
an unsupported tablet ignored without breaking supported devices,
keyboard commands with Shift/Backspace/Ctrl+C, more than 256 keyboard
reports crossing transfer and event ring boundaries, graphical mouse
clicks and dragging verified by screenshot pixels, ELF execution,
device disconnect and restored PS/2 keyboard input. The tests confirm
zero reported USB errors and unchanged graphical ISO hash. Boot
self-tests validate descriptor parsing and keyboard-report decoding.

This initial USB subsystem is not a general hardware driver. It has
no hubs, SuperSpeed device enumeration, USB mass storage, USB audio,
general HID report-descriptor parsing, hotplug attach enumeration,
USB interrupt delivery, USB suspend/resume, multiple controllers,
IOMMU isolation or production reliability qualification. The QEMU
controller identity is checked but not a cryptographic hardware trust
boundary. No host physical USB controller or device was attached,
reset or modified.

The expanded USB acceptance passed in both BIOS and UEFI. All twelve
boot/fault cases, both serial shell, both PS/2 keyboard/VGA, twelve
storage, two network and two graphics cases passed (34 final VM cases
including USB). Clean freestanding builds and graphical ISO generation
passed. No installed-system or physical hardware changes were made.


## Version 0.0.23: USB mass storage and read-only FAT32

The existing QEMU xHCI driver now accepts one directly attached
USB mass storage device with a single SCSI-transparent (08/06/50)
interface and two bulk endpoints. High-speed and full-speed endpoint
sizes are validated. Separate bulk-IN/OUT transfer rings use the same
bounded completion checks and static DMA buffer model as the HID
driver. While awaiting bulk completion, other devices' HID events and
port-change events are dispatched. No physical USB passthrough is
required or recommended.

The SCSI transport implements Bulk-Only Transport with 31-byte CBWs
and 13-byte CSWs, monotonic tags, data-direction and length fields,
signature/tag/residue/status verification, and bounded transfers.
It issues INQUIRY, TEST UNIT READY, REQUEST SENSE, READ CAPACITY(10)
and single-sector READ(10). Only 512-byte logical sectors and
32-bit LBA capacity are supported. The only data-out transfer is
the CBW command wrapper; no SCSI write command is implemented.
Unsupported devices or unsuccessful initialization leave storage
unavailable. Transport failure invalidates the disk; no BOT reset
recovery, LUN discovery or media-change recovery is implemented.
Device removal clears the capacity and invalidates the FAT mount;
already imported RAMFS files are unaffected.

The initial FAT32 driver is read-only and uses the USB sector API.
It recognizes an unpartitioned FAT32 volume or one primary MBR
partition of type 0b/0c. Mount validates the boot signature, BPB
sector/cluster sizes, FAT32 version, reserved region, FAT sizes,
volume bounds, FAT32 cluster count, active FAT index and root
cluster. FAT entries are range checked, and file/directory traversals
have cycle detection and bounded chain lengths. The reader supports
nested directories and restricted ASCII 8.3 names (letters, digits,
underscore, hyphen), case-insensitive lookup, fragmented files and
zero-length files. Long filename records, volume labels and deleted
entries are ignored. Paths are absolute and limited to eight
components. File reads are limited to 16 KiB and reject a chain
that does not end exactly after the required data. Directory scans
are bounded to 128 clusters and 4096 records per scan; shell listings
show at most 128 entries.

The removable volume is separate from the existing RAMFS/GhostFS
namespace. The shell commands access it directly:

    media
    mount
    fls /
    fls /DOCS
    fcat /HELLO.TXT
    import /HELLO.TXT /tmp/usbnote
    cat /tmp/usbnote
    umount

media reports capacity and mount state. import creates a new file
in RAMFS, without overwriting an existing file or changing the USB
volume. The imported file can be saved to a separately prepared
GhostFS volume using the existing sync command. There is no FAT32
write, repair, formatting, VFS mount-point integration, GUI removable
volume browser, GPT, exFAT, FAT12/16 or long-name support.

### Removable-media acceptance

    cd kernel/independent
    python3 -B removable_smoke.py

The runner creates disposable sparse 64 MiB FAT32 images in private
temporary directories, including unpartitioned and MBR-partitioned
volumes and a malformed BPB. It attaches them to the emulated
USB 2 xHCI bus alongside a USB keyboard. Six cases passed, three
per firmware mode. Valid volumes passed root and nested listings,
fragmented-file reads, empty-file reads, missing-file rejection,
cyclic and truncated cluster-chain rejection, oversized-file
rejection, parent-path rejection, import and RAMFS readback,
unmount/remount, repeated bulk ring reuse and hot removal.
Malformed BPBs were rejected. All six cases passed USB keyboard
input after storage removal. Disk image SHA-256 digests remained
unchanged even though the disposable USB image was attached writable;
the ISO hash also remained unchanged.

The driver remains limited to the QEMU xHCI model, boot enumeration,
one mass storage device, polled I/O, single-sector reads and bounded
filesystem operations. USB hubs, SuperSpeed, UAS, asynchronous
storage, physical device validation and production filesystem
compatibility remain unimplemented. No physical device was used.

All 40 final VM cases passed: six removable-media, twelve boot/fault,
two serial shell, two PS/2 keyboard/VGA, twelve persistent storage,
two network, two graphics, and two USB HID cases. Clean freestanding
builds and graphical ISO generation passed. No installed-system or
physical hardware changes were made.


## Version 0.0.24: native HDA playback and WAV player

The native audio layer accepts bounded PCM samples, converts mono to
stereo, applies integer software gain (0–100%, default 50%), and
passes signed 16-bit interleaved stereo samples to a playback driver.
Supported input rates are 44.1 and 48 kHz. The PCM staging buffer has
16,384 stereo frames; the shell WAV player remains subject to the
16 KiB RAMFS file limit. A built-in low-amplitude 440 Hz triangle
tone plays for 250 ms. No floating point or hosted audio library
is required by the guest.

The initial Intel HDA controller driver binds PCI 8086:2668
(class 040300), tested with QEMU intel-hda and hda-output. It
validates the BAR size, maps a dedicated supervisor-only writable,
NX, cache-disabled aperture at 0xc0200000, resets the controller
and discovers a codec, audio function group, stereo DAC and directly
connected output pin using immediate commands. It configures the
output pin, stream tag and converter sample format; codec amplifier
gain is initialized when supported. The hardware topology support
is deliberately narrow, not a general codec routing engine.

The driver uses a 128 KiB aligned DMA buffer and two buffer-descriptor
entries (PCM plus a silence tail). Playback is synchronous, with a
bounded PIT-based completion wait, link position checks and stream
error checks. It stops the stream after playback, and disables bus
mastering on failure. There is no continuous producer/consumer refill,
multi-client mixer, DMA interrupt processing, underrun recovery or
sample-accurate hardware scheduling. A guest paused for a long time
may repeat cyclic DMA data before polling resumes.

The WAV parser verifies the RIFF/WAVE size, chunk boundaries and
padding, a single PCM fmt and data chunk, channels, sample rate,
bit depth, block alignment, byte rate and frame-aligned sample data.
Unknown bounded chunks are skipped. Only classic 16-byte PCM format
chunks are accepted; compressed WAV and extensible formats are not.
The shell player reads a file from the existing VFS. USB WAV files
can first be imported from a mounted FAT32 volume into RAMFS.

    audio
    volume 50
    tone
    mount
    import /MONO.WAV /tmp/song
    play /tmp/song

audio reports the driver state, codec/DAC/pin IDs, last DMA position,
errors, software volume and successful playback count. Invalid WAV
files or out-of-range volume requests return an error. With no HDA
controller, playback returns -19; the shell remains usable.

### Audio acceptance

    cd kernel/independent
    python3 -B audio_smoke.py

The test creates a temporary USB FAT32 disk with generated mono
48 kHz and stereo 44.1 kHz WAV files and a malformed WAV. The QEMU
HDA output codec sends audio exclusively to a temporary WAV capture
backend, never to host speakers. Both BIOS and UEFI passed
controller initialization, simultaneous USB storage operation,
file import, malformed WAV rejection, invalid volume rejection,
repeated playback, full/quarter/mute software gain and normal ELF
execution after playback. Frequency and amplitude analysis of
captured PCM verifies the 440 Hz tone, 660 Hz mono at full and
quarter gain, stereo 880/990 Hz channel separation and a sustained
silent interval after mute. The USB disk and ISO hashes are checked
for changes. The capture backend may leave RIFF length fields zero
on SIGTERM; the test validates its PCM header and analyzes actual
sample bytes instead of assuming a finalized file.

An initial MMIO mapping check compared an entire existing page-table
entry, including the CPU-set accessed bit. Masking the flag bits when
comparing the page-table address fixed audio/USB coexistence.

Limitations: one playback stream and one narrow direct-DAC codec
topology, no recording, general hardware codec support, resampling
inside the kernel, user audio syscalls, continuous streaming,
graphical media player, hardware volume UI, jack detection, suspend
or physical sound hardware qualification. The PCI identity is not
a physical-hardware safety boundary. Only virtual audio hardware
was tested. No host audio settings or installed OS were changed.

All 42 final VM cases passed: two audio, six removable-media,
twelve boot/fault, two serial shell, two PS/2 keyboard/VGA, twelve
persistent storage, two network, two graphics and two USB HID
cases. Clean kernel builds and graphical ISO generation passed.
The boot test's expected marker list was updated for the new audio
self-test before the successful full run.


## Version 0.0.25: native NVMe, AHCI and GPT

The common storage interface provides named device lookup, capacity
in 512-byte logical sectors and bounds-checked sector reads. The
four supported backends are virtio, usb, nvme and ahci. Existing
GhostFS reads and FAT32 reads now go through this interface; the
existing explicitly prepared VirtIO GhostFS snapshot writer remains
separate. There is no general block write API.

The initial NVMe driver binds PCI 1b36:0010 (class 010802), validates
the 64-bit BAR and maps supervisor-only NX cache-disabled MMIO.
It configures aligned admin and I/O submission/completion queues
with 16 entries each, controller enable/reset, Identify Controller,
Identify Namespace 1, Create I/O Completion Queue, Create I/O
Submission Queue and single-sector Read. It checks completion phase,
command ID, queue ID, queue head and status; failures invalidate
the device and disable bus mastering. Only a conventional namespace
with 512-byte LBAs, no metadata or protection information, and
4 KiB host memory pages is accepted. No write opcode is issued.

The initial AHCI driver binds PCI 8086:2922 (class 010601), validates
the ABAR and maps separate supervisor MMIO. It rejects firmware
ownership and ambiguous multiple ATA disks, skips optical/ATAPI
ports, and configures a single selected SATA port without a
whole-controller reset. It stops the selected command engine before
changing its command-list and received-FIS addresses. It uses one
command slot, an aligned command table, one PRDT entry and a 512-byte
DMA bounce buffer. IDENTIFY DEVICE validates LBA48 and sector size;
READ DMA EXT reads one sector. Completion, task-file errors and
transferred byte counts are checked. No disk write or erase command
is implemented.

Both new drivers are deliberately opt-in: storage scan requires a
KVM CPUID signature and probes once per boot. This is a lab guard,
not a guarantee of physical-device safety or a trusted hardware
identity. Use only QEMU-emulated controllers with disposable images;
do not pass through physical controllers or attach host block devices.
No changes are made to disk contents by the new driver commands.

The read-only GPT inspector requires a protective MBR (no hybrid
entries), valid revision 1.0 primary and backup GPT headers,
matching disk GUID, usable bounds, entry counts and entry-array
CRCs. It checks both header CRCs, both partition-array CRCs and
byte-for-byte array agreement. Up to 128 entries of 128 bytes are
supported. It rejects nonzero entries with missing/duplicate
partition GUIDs, overlaps or invalid LBA ranges. A partition-relative
read is bounds checked before translation to an absolute LBA.
There is no repair, creation, resizing, deletion or formatting.

    storage
    storage scan
    gpt nvme
    gpt ahci
    sector nvme 2048
    partread ahci 1 0

storage reports capacities of all four backends. sector and partread
print CRC32 of one sector, rather than dumping potentially binary
data into the terminal. Existing disk/sync, USB mount/import and
play commands retain their prior behavior. Neither NVMe nor AHCI
is selected for GhostFS persistence or FAT32 mounting yet.

### Acceptance

    cd kernel/independent
    python3 -B native_storage_smoke.py

The runner creates independent 16 MiB disposable GPT disk images
for emulated NVMe and SATA controllers and tests them concurrently
in eight BIOS/UEFI guests. Valid tables, known sector CRCs, first
and last partition sectors, invalid offsets and LBAs, repeated
queue reuse, corrupt header/entry CRCs, overlapping partitions and
hybrid MBR rejection were verified. NVMe uses a read-only backend;
the QEMU IDE disk model refuses a read-only attachment, so the
disposable SATA image is writable at the backend while the guest
driver issues only read-oriented commands. The initial UEFI test
observed a repaired primary GPT on a writable NVMe fixture; the
read-only NVMe fixture and both-corrupt AHCI headers in UEFI avoid
that firmware repair ambiguity. All accepted runs verified
unchanged SHA-256 hashes for both disk images and the ISO.

Limitations: polled single-sector I/O, one NVMe namespace and one
SATA disk, no NCQ, scatter/gather, asynchronous requests, interrupts,
SMART, TRIM, 4Kn, hotplug, IOMMU or physical hardware qualification.
The GPT implementation is a strict inspection/read layer, not a
partition editor. The shared storage interface is read-only; a
general block cache, partition-backed VFS mounts, storage writes
and boot/install support remain future work.

All 50 final VM acceptance/regression cases passed (eight new
native-storage cases and 42 existing cases), and clean kernel
and graphical ISO builds passed. The first UEFI USB HID guest
timed out before the kernel banner; a fresh run passed both
firmware modes. The underlying startup timeout remains unexplained.
No physical drives, host controller passthrough or installed-system
configuration changes were used.


## Version 0.0.26: ACPI, APIC and power lifecycle

The native ACPI discovery path consumes the Multiboot2 old/new
ACPI RSDP tags, verifies the legacy and extended checksums, and
follows the RSDT or XSDT. Only bounded tables below the existing
first-GiB identity mapping and wholly inside a firmware-reserved,
ACPI-reclaimable or ACPI-NVS memory-map region are accepted.
Table lengths, signatures and checksums are validated. Invalid
or absent ACPI leaves the original shell and PIC/PIT path usable.

MADT parsing records up to 64 processor entries (local APIC and
x2APIC record formats), enabled flags, processor UIDs, local APIC
base override, I/O APIC records and ISA interrupt source override
count. Invalid entry lengths, duplicate CPU/APIC identities and
bad controller alignment are rejected. CPU discovery is not SMP
startup: only the boot processor executes kernel code.

On KVM guests with xAPIC enabled, the local APIC base must match
the APIC-base MSR, and the actual local APIC ID must match an
enabled MADT processor. The local and I/O APIC pages are mapped
in separate supervisor-only NX cache-disabled MMIO apertures.
The single supported I/O APIC is inspected for ID, version and
redirection-entry count; its interrupt routing table is not changed.
An IDT handler at vector 0x50 acknowledges real local APIC
interrupts with EOI, and vector 0xff is a spurious interrupt return.
The diagnostic shell commands send a fixed self-IPI and program a
one-shot local APIC timer. They use bounded interrupt windows and
restore the original task-priority/spurious-vector settings. The
timer refuses an active unmasked timer, permits takeover of a
masked firmware timer, restores its LVT/divide settings, and
leaves the initial count zero. The scheduler, keyboard and mouse
continue to use the existing legacy PIC/PIT routing. No AP startup,
IOAPIC IRQ routing or x2APIC MMIO/MSR driver is implemented.

FADT parsing validates the legacy PM1 control register and the
optional reset GAS. The DSDT is checksum-validated; a restricted
static Name(_S5_, Package(...)) decoder extracts the two sleep
types and rejects ambiguous or malformed matches. This is not a
general AML interpreter and does not establish arbitrary AML
namespace semantics. Power writes are restricted to the tested
Q35 KVM lab register layout (PM1a 0x604, no PM1b, optional SMI
port 0xb2, reset port 0xcf9 with value 6 or 15). The power commands
require the literal confirm argument. S5 enables ACPI mode if
necessary, then writes the validated sleep type and SLP_EN.
Reboot writes the FADT reset register. Failed or unsupported
power operations return an error rather than halting silently.
These commands do not implicitly save unsynced RAMFS changes;
use the existing explicit sync command before power operations
when a prepared GhostFS volume is mounted.

    acpi
    cpus
    apic
    apic timer
    shutdown confirm
    reboot confirm

### Acceptance

    cd kernel/independent
    python3 -B acpi_smoke.py

Five disposable KVM guest cases passed. In BIOS and UEFI, one-
and four-processor guests verified enabled processor discovery,
four real local APIC self-IPIs and three one-shot timer interrupts,
normal Ring 3 ELF execution after the interrupts, and rejection
of unconfirmed power operations. One-processor guests shut down
with a guest-originated QMP SHUTDOWN event and normal process
exit. Four-processor guests generated a guest-originated RESET
event and booted again to the shell. A BIOS guest with ACPI off
rejected APIC and power commands and retained ELF execution.
The ISO hash remained unchanged.

Development corrections: the QEMU FADT reset value includes 15,
not just the initially allowed value 6. UEFI can leave a masked
timer configured; the diagnostic now permits taking ownership of
that masked timer while refusing active unmasked ones. The QEMU
no-ACPI test uses the q35,acpi=off machine property rather than
the unsupported -no-acpi switch.

Limitations: no general AML interpreter, ACPI SCI/GPE handling,
ACPI sleep/resume, battery or thermal management, CPU frequency
scaling, I/O APIC routing migration, SMP startup, multicore
scheduling, physical hardware qualification or arbitrary ACPI
power-register support. The KVM signature and register checks are
a lab guard, not proof that hardware passthrough is safe. No
physical power operations or installed-system changes were made.

All 55 final VM acceptance/regression cases passed (five new ACPI
cases and 50 existing cases). The clean kernel and graphical ISO
builds passed. All power operations occurred inside disposable guests;
no physical controllers, host disks or installed-system changes
were made.


## Version 0.0.27: native SMP and parallel kernel work scheduling

The opt-in SMP subsystem consumes enabled processor IDs from the
validated ACPI topology. It requires the existing KVM/xAPIC lab
environment and supports up to eight executing logical processors
(including the bootstrap processor). Larger or unsupported topologies
are rejected before sending startup IPIs.

The bootstrap processor validates that conventional RAM at 0x8000
is available and does not overlap the Multiboot information block.
The AP trampoline is copied there with the kernel CR3, stack table
and C entry point patched into the copied image. The page changes
from writable/NX to read-only/executable before startup; it remains
reserved and RX for the rest of the boot because APs retain its GDT.
Each AP is started with targeted INIT and SIPI operations separated
by bounded PIT channel 2 delays. The trampoline enters protected
mode, enables PAE, long mode, NX and write protection, and selects
a private stack by CPUID APIC ID. Each AP loads the shared IDT,
checks its stack bounds/canary and local APIC ID, masks its local
interrupt sources, and publishes its online state with release
ordering. Startup is sequential and bounded. A partial startup
failure disables work submission and is not retried.

The APs remain in kernel mode on the kernel page tables. Each has
a separate 16 KiB static stack with a canary. The bootstrap processor
retains its existing kernel and scheduler stacks. AP idle loops use
STI/HLT/CLI; targeted fixed IPIs at vector 0x51 wake them and increment
per-CPU atomic interrupt counters before acknowledging the local APIC.
The existing PIC/PIT and Ring 3 scheduling path remains BSP-only.

The bounded shared work queue schedules one initial affinity-pinned
job per online CPU and then allows any participating CPU to claim
remaining jobs. A rendezvous ensures all participating CPUs are
present before work begins. A spinlock protects queue claims and a
separate spinlock protects a shared counter. A second shared counter
uses atomic fetch-add. Each batch requires one acknowledged targeted
IPI per AP, four jobs per online CPU, and exactly 1024 increments
per job in both counters. Completion uses release/acquire ordering;
the queue is reinitialized under its lock before the next batch.
This is parallel kernel work scheduling, not a preemptive multicore
process/thread scheduler. There is no AP userspace entry, per-CPU
TSS, independent process scheduling, migration, TLB shootdown,
CPU hotplug or AP suspend/resume. Most existing kernel subsystems
are intentionally not called concurrently from AP workers.

    cpus
    smp
    smp start
    smp run

SMP is not started automatically. smp start is idempotent after
success. smp run requires successful startup, including on a
single-processor guest. Failed startup/work batches cannot be
retried until reboot. Per-CPU counters and queue totals are visible
through smp and smp run. Spinlocks are used only in the controlled
work queue, not across arbitrary kernel subsystems.

### Acceptance

    cd kernel/independent
    python3 -B smp_smoke.py

Nine cases passed: BIOS and UEFI with one, two and four processors;
BIOS with eight processors; BIOS capacity rejection with nine
processors; and BIOS without ACPI. Supported configurations each
completed ten repeated work batches with exact atomic and lock
totals, every CPU executing work and every AP acknowledging one IPI
per batch. Ring 3 ELF execution between batches and the original
APIC diagnostics remained functional. Guest power-off was verified
with QMP events; four-processor guests rebooted, started their APs
again and completed another batch. The ISO hash was unchanged.
Only emulated KVM guests were used. Eight-processor UEFI, arbitrary
physical systems, concurrent driver use and full SMP scheduling
remain unverified or unimplemented.

All 64 final VM acceptance/regression cases passed (nine new SMP
cases and 55 existing cases). Clean kernel and graphical ISO builds
passed. An initial UEFI audio guest timed out before its kernel
banner; a fresh run passed both firmware modes. The cause of that
firmware-stage timeout remains unconfirmed.


## Version 0.0.28: preemptive AP userspace scheduling

The experimental multicore userspace scheduler is opt-in after SMP
startup. It uses up to three application processors (APs) while the
bootstrap processor (BSP) retains the original single-CPU shell,
process scheduler and device-service paths. Four isolated tasks are
prepared on the BSP using the existing page allocator and process
address-space builder. Their address spaces include the supervisor-only
APIC/MMIO aperture needed by interrupt handlers. No user permission
is granted to this aperture.

Each AP has a private GDT, 64-bit TSS, 16 KiB privilege-transition
stack with a canary, saved kernel continuation and current-task
pointer. The AP scheduler uses a separate bounded run queue per
processor, protected by a shared spinlock. Local APIC one-shot
timers deliver vector 0x52 and save the complete general-register
and IRETQ frame on preemption. The scheduler switches CR3 before
entering Ring 3 and returns to kernel CR3 before requeuing or
publishing task completion. AP FPU/SIMD use is unsupported and
traps rather than silently sharing floating-point register state.

Two tasks are affinity-pinned. Flexible tasks may be stolen by an
eligible idle processor or explicitly moved after a timer slice.
A pending migration cannot be stolen back by its previous CPU
before it has actually executed elsewhere. Task ownership, queue
membership, state transitions and completion are protected by the
scheduler lock. Task code, data and stack remain separate; completed
tasks are reclaimed by the BSP only after all four tasks have
returned from their user address spaces. A task spinning beyond
20 preemption slices is terminated with status 124. A fatal
supervisor timeout leaves the batch unavailable rather than
reusing potentially live task memory.

The AP-specific syscall path exposes only diagnostic ping, exit,
PID, preemption count and CPU index. Other calls return -38;
the original BSP syscall semantics are unchanged. These are
controlled built-in workloads, not a general application ABI.
The experimental program checks preserved register/stack values,
private data, syscall rejection, and timer preemption. One task
deliberately reads supervisor MMIO and must fault with vector 14,
error 5 and the exact fault address. Another task spins to the
slice limit and exercises migration when multiple APs participate.

    smp start
    smp user
    smp sched

The initial acceptance run passed BIOS and UEFI with one through
four processors, but intermittently failed the eight-CPU migration
assertion because an eligible idle CPU could steal back its former
task before the destination ran it. The migration-pending rule
corrects that race. The final acceptance run passed all ten cases:
BIOS/UEFI with one, two, three and four logical CPUs, BIOS with
eight CPUs, and BIOS with ACPI disabled. One-CPU and missing-ACPI
guests safely reject AP userspace scheduling; multi-CPU guests run
five repeated batches and validate affinity, preemption, task
migration when at least two APs participate, fault isolation,
slice-budget termination, memory reclamation and normal BSP ELF
execution between batches. Four-CPU guests also verify reboot and
AP restart. Eight-CPU guests still use at most three APs for the
experimental user scheduler. The separate kernel SMP work queue
remains available across all supported online processors.

    cd kernel/independent
    python3 -B mp_smoke.py

Limitations: no arbitrary multicore ELF launch, concurrent access
to VFS/network/GUI, FPU context switching, general SMP-safe physical
allocation, blocking/wakeup semantics on APs, priority scheduling,
calibrated real-time quantum, task migration involving the BSP,
general TLB shootdown, physical hardware validation or production
qualification. The slice budget is not a calibrated wall-clock
deadline. The observed concurrent-context high-water mark counts
dispatched contexts, not a measurement of hardware utilization.

All 74 final VM acceptance/regression cases passed (ten AP userspace
scheduler cases and 64 previous cases). Clean kernel and graphical ISO
builds passed. The first storage regression encountered a host QEMU
asynchronous I/O error before the UEFI kernel banner; a fresh run
passed all eight storage cases. No physical hardware or installed OS
configuration was changed.


## Version 0.0.29: synchronized memory and native AP ELF execution

The physical page allocator serializes bitmap changes and free-page
accounting using an acquire/release spinlock. Allocation reserves a
unique frame before clearing it and returning it to the caller.
Free rejects invalid or already-free frames. Initialization is
still bootstrap-only; allocation/free are supervisor operations
and require exclusive ownership of the frame being released.
Allocator calls are not made from interrupt handlers.

Each user address space now has an atomic exclusive lifecycle
claim. Construction, shared-page modification and destruction
take the mutation claim; execution takes the active claim before
loading CR3 and releases it only after restoring the kernel CR3.
An active address space cannot be mutated, destroyed or entered
by a second CPU. Address spaces remain single-executor, with no
shared multithreaded userspace address spaces. Non-global TLB
entries are flushed by the existing CR3 switches. Process
reclamation stops if address-space destruction fails.

The SMP work-queue diagnostics now concurrently allocate four
test frames per CPU. They verify zero initialization, uniqueness
and CPU-specific contents while all frames are simultaneously
reserved. APs also construct and enter private page tables during
the rendezvous; the BSP must reject destruction and shared-map
changes to those remotely active spaces. All test allocations and
page tables are reclaimed before success is reported.

A dedicated TLB test uses a shared supervisor-only NX mapping at
0xc0c00000 and targeted IPI vector 0x53. All online APs first
invalidate and read the original frame, then acknowledge a
remapping and verify the replacement frame, then invalidate the
unmapped address. The BSP invalidates locally and waits for
release/acquire acknowledgements from every AP before returning
either physical frame to the allocator. Failure quarantines the
frames and prevents retry. This is a bounded shootdown protocol
for the diagnostic shared mapping, not a general asynchronous
shootdown mechanism for arbitrary live virtual-address edits.
The existing driver apertures are not dynamically remapped by
this command.

The AP scheduler now constructs independent process address
spaces concurrently from an immutable, validated native ELF
image or the existing diagnostic program. A per-task atomic
ownership lock protects preparation and execution; the scheduler
lock protects queue transitions, affinity and migration. Each
task has a 16-byte-aligned 512-byte FXSAVE64 image initialized to
clean x87 and SSE state. AP startup enables x87, SSE/SSE2 and
FXSAVE support; each dispatch restores and each return saves
the task's register state. Kernel code remains compiled with
general registers only. AVX/XSAVE and BSP floating-point
context switching are not provided.

    smp start
    smp run
    smp tlb
    smp user
    smp elf /bin/hello
    smp elf /tmp/mpcheck 42
    smp sched

The ELF command starts four independent copies of a compatible
native executable, passing the optional integer as RDI. It
accepts the existing two-segment static ELF64 format and loads
the image from the VFS. Each copy has its own code, stack,
data, page tables, FPU state and bounded 256-byte output buffer.
The AP syscall subset is diagnostic ping (0), bounded byte sum
(1), exit (2), PID (3), preemption count (4), buffered console
write (21) and CPU index (40). Unsupported calls return -38.
Pointer checks use the existing user-range validator. Output is
drained on the BSP after completion, not directly from an AP.
The four-copy batch returns an error if any task faults, exceeds
20 slices or exits unsuccessfully. The BSP scheduler and original
device-service syscall paths are unchanged. Failed supervisor
batches retain potentially active resources and disable retry.

### Acceptance

    cd kernel/independent
    python3 -B mp_memory_smoke.py

Five new KVM guest cases passed: BIOS/UEFI with two and four
logical CPUs, and BIOS with eight CPUs. The test compiles
mp_fixture.S independently using user_app.ld, constructs a
disposable FAT32 USB image, imports the ELF and runs it through
the native scheduler. Repeated allocation and TLB diagnostics
verify remote active-space protection and acknowledgement of
remap/unmap from every AP. The imported program verifies
private data, x87 stack and SSE register preservation, distinct
x87/MXCSR control settings, invalid-pointer rejection and
unsupported syscall rejection. All four copies migrate when
multiple participating APs exist. The suite also executes the
existing /bin/hello ELF, rejects malformed/missing files, verifies
four deliberate supervisor-access faults and four slice-limit
terminations, checks page accounting after every batch, and
runs the original BSP ELF path. The ISO and disposable USB image
hashes are unchanged.

Limitations: up to eight online CPUs, up to three APs executing
four isolated native tasks per batch. No general shared
address-space threading, dynamic userspace VM API, demand paging,
copy-on-write, generalized live mapping updates, AVX/XSAVE,
concurrent VFS/network/GUI calls, SMP-safe driver services,
process table integration or physical hardware qualification.
This is not a production SMP kernel or a Linux-compatible ELF ABI.

All 79 final VM acceptance/regression cases passed (five new
memory/ELF cases and 74 existing cases). Clean kernel and graphical
ISO builds passed. An initial UEFI USB HID guest timed out before
the kernel banner; a fresh run passed both USB HID cases. The
underlying firmware-stage timeout remains unexplained. No physical
hardware or installed-system configuration was changed.


## Version 0.0.30: dynamic virtual memory and native thread groups

Isolated AP userspace tasks now have two bounded anonymous virtual
memory areas in their existing user page table. The heap begins at
0x40010000 and supports up to 32 pages; anonymous mappings begin
at 0x40030000 and support another 32 pages. Reservation does not
allocate physical memory. The heap syscall sets the number of
reserved pages, returns the new break, and accepts UINT64_MAX to
query it. Shrinking to zero releases the entire heap. Anonymous
maps reserve contiguous pages with first-fit placement; page-aligned
unmap releases a fully reserved range. Only read/write, non-executable
anonymous mappings are supported.

A recoverable Ring 3 page-fault entry preserves all general registers
and returns to the interrupted instruction after a valid fault is
resolved. A first read of an anonymous page maps a permanently
reserved immutable zero page read-only. The first write to that
mapping allocates a private zeroed page (zero-page copy-on-write).
A write-first fault allocates a private page directly. Invalid
addresses, NX instruction fetch, unreserved pages and other
protection violations follow the existing fatal user-fault path.
Unmapping invalidates the local TLB entry before releasing a private
frame. Address-space destruction releases all remaining anonymous
frames and reservations. No general fork-style COW or file-backed
paging is implemented.

The active address-space claim continues to exclude other CPUs
from a mutable isolated process. Dynamic PTE changes are made on
the sole active CPU with interrupts disabled. CR3 switches flush
non-global TLB entries on migration. The previously implemented
cross-CPU TLB shootdown diagnostic remains separate.

AP native syscall additions:

    41: heap pages (RDI; UINT64_MAX queries)
    42: anonymous map (RDI pages, RSI flags = 3 for RW)
    43: unmap (RDI address, RSI page count)
    44: handled demand-fault count
    45: handled zero-page COW count

The bounded byte-sum and buffered console syscalls accept resident
dynamic ranges after validating every page. They do not fault in
unbacked pages from kernel mode.

A separate fixed-layout thread-group mode loads one validated ELF
image and starts four independent execution contexts sharing the
same code, data and page-table root. Each context has its own
stack with an unmapped guard, GPR context, FXSAVE64 state, scheduler
ownership, output buffer and execution budget. RDI receives the
supplied argument, RSI the thread index (0 through 3); syscall 3
returns the individual context ID. The shared address-space active
count prevents exclusive entry, mutation and destruction until all
executors have returned to kernel CR3. Multiple APs can execute the
same root concurrently. Thread groups intentionally disallow live
dynamic mapping changes and recoverable anonymous faults. Their
fixed stacks and shared data are prepared before publication.
Group memory is reclaimed once all contexts finish, fault or time
out; no user thread-create/join syscalls are implemented.

    smp start
    smp elf /tmp/mpcheck 42
    smp threads /tmp/mpcheck 43
    smp sched

The new standalone acceptance runner builds vm_fixture.S using
user_app.ld, imports the ELF from a disposable FAT32 USB disk,
and exercises demand allocation, zero-page COW, heap shrink and
regrowth, unmap/reuse, resident syscall pointers, migration,
invalid argument rejection, NX faults, unmapped access, shared
atomic counters, distinct thread stacks and FPU context. The
strengthened suite also checks shared-root concurrency counters,
thread stack guard faults, per-context timeout termination and
complete page-accounting recovery.

    cd kernel/independent
    python3 -B vm_smoke.py

Limitations: the AP syscall ABI remains restricted; up to four
contexts on three APs, 128 KiB heap and 128 KiB anonymous mapping
area per isolated process. No general malloc library, file-backed
mmap, arbitrary-address mapping, swapping, fork-style COW, dynamic
thread creation/join, futexes, TLS register ABI, concurrent live
shared-root PTE updates, SMP-safe general driver services or
physical hardware qualification. Thread groups share memory and
are not mutually isolated security principals. Only virtual
hardware is used.

All 84 final VM acceptance/regression cases passed (five new
dynamic-VM/thread-group cases and 79 existing cases). Clean kernel
and graphical ISO builds passed. An initial UEFI acceptance guest
timed out before the kernel banner; a fresh run passed all five
cases. The underlying firmware-stage timeout remains unexplained.
No installed-system or physical hardware configuration was changed.


## Version 0.0.31: dynamic native thread lifecycle and synchronization

The new smp life command loads one compatible ELF and initially
starts only its leader. Three additional stack mappings and
four 64-byte TLS areas are reserved in advance. A user syscall
may create another context at an executable address within the
validated ELF text segment, pass an integer argument in RDI,
and receive the thread slot index in RSI on entry. The ELF's
entire declared data memory size (including BSS) must fit below
offset 0xe00, which reserves the TLS areas. Thread stack and TLS
storage are zeroed on slot reuse. The shared-root page tables
remain fixed during execution.

The scheduler manages live, ready, running, blocked, exited,
faulted and joined states. Handles encode a slot and generation
and cannot be reused after a successful join. Joining is
single-consumer and returns the target's exit status; self-join,
joining the leader, join cycles, stale handles and conflicting
joiners are rejected. The leader may exit before other threads;
the group is not reclaimed until every live context terminates.
Normal exit status is an unsigned byte, user exceptions return
128 plus the exception vector, slice/dispatch exhaustion returns
124, deferred cancellation returns 125, and an entirely blocked
group with no remaining runnable producer is terminated with
deadlock status 35. Joined child failures are observable by their
joiner; an unjoined failing child makes the batch fail.

The existing scheduler lock serializes lifecycle metadata,
wait queues, mutex ownership and wakeup publication. A blocking
syscall saves the complete userspace frame before leaving the
CPU. Wakeups that race this transition are recorded in the
context until its previous CPU has left the address space and
released ownership. This prevents two CPUs from dispatching
the same thread concurrently. Waiters are removed on termination.
A canceled blocked joiner releases its join reservation if the
join has not already been fulfilled. Cancellation is deferred to
a scheduler boundary, not asynchronous unwinding of kernel code.

Futex wait compares an aligned 32-bit shared data word against
an expected value under the scheduler lock and blocks only on a
match. Wake targets a bounded number of matching waiters. Userspace
must use atomic predicate updates and recheck the predicate.
There are eight kernel-managed mutex keys per group; a mutex
cannot be recursively locked or unlocked by a non-owner.
Condition wait atomically releases an owned mutex and publishes
a wait; signaling transfers the waiter to mutex acquisition
before it can return. Conditions must be used with a predicate
loop. Mutexes owned by a terminating thread are released and
handed off automatically. These are non-robust mutexes: no
owner-death consistency recovery is provided. Fair ordering
and priority inheritance are not guaranteed.

TLS uses the FS-base MSR, set only through the lifecycle syscall
to zero or the current thread's assigned 64-byte data region.
The base is restored before every Ring 3 dispatch, including
after migration, and reset on return to the AP kernel. Direct
FSGSBASE instructions are disabled. Thread contexts retain their
existing independent stacks and x87/SSE state. As with the
previous shared-root mode, all group members can access each
other's mapped memory; TLS is a convenience, not an isolation
boundary.

AP lifecycle syscall ABI (INT 0x80, RAX number, RDI and RSI
arguments, RAX result; negative values are errors):

| Number | Name | Arguments / result |
| --- | --- | --- |
| 46 | thread_create | entry, argument / handle |
| 47 | thread_join | handle / exit status |
| 48 | futex_wait | aligned data address, expected u32 / 0 or -11 |
| 49 | futex_wake | address, maximum 1..4 / awakened count |
| 50 | mutex_lock | data key / 0 |
| 51 | mutex_unlock | data key / 0 |
| 52 | cond_wait | condition key, mutex key / 0 with mutex held |
| 53 | cond_signal | condition key, maximum 1..4 / signaled count |
| 54 | tls_set | zero or assigned TLS base / 0 |
| 55 | tls_get | current configured FS base |
| 56 | thread_self | current generation-tagged handle |
| 57 | yield | 0 after reschedule |
| 58 | thread_cancel | non-leader child handle / request status |

Synchronization keys must be aligned words wholly within the
shared data page below the reserved TLS region. Lifecycle
syscalls are available only in smp life batches. Shared-root
live page-table mutations and unrestricted driver syscalls
remain disabled. There are at most four simultaneous contexts,
64 child creations per batch, 256 dispatches and 20 timer
preemptions per context. A supervisor timeout retains potentially
active resources and disables further batches.

    smp start
    smp life /tmp/mpcheck 42
    smp sched

### Acceptance

    cd kernel/independent
    python3 -B life_smoke.py

The runner compiles an independent ELF using user_app.ld and
imports it from a disposable FAT32 USB image. Five final cases
passed: BIOS and UEFI with two and four logical CPUs, and BIOS
with eight CPUs. Each guest repeats creation, three simultaneous
child threads, condition waits and signaling, futex predicate
checks, mutex-protected counter updates, join status delivery,
stale-handle rejection, slot reuse and TLS checks. It also tests
deadlock termination, children surviving leader exit, mutex
release on owner exit, joining a deliberate page fault, deferred
cancellation and yield-budget termination. Every batch restores
the physical free-page count. The USB image and ISO remain
unchanged; original TLB and BSP ELF commands still work.

Limitations: bounded foreground thread groups only, no general
process spawn/exec/waitpid service across groups, no kernel-wide
SMP-safe filesystem/network/GUI syscalls, no timed waits,
priority inheritance, robust mutex recovery, POSIX compatibility,
dynamic shared-root page-table edits or physical hardware
qualification. These are native experimental interfaces, not
a pthreads implementation or production security boundary.

All 89 final VM acceptance/regression cases passed (five new
lifecycle cases and 84 existing cases). Clean kernel and graphical
ISO builds passed. No installed-system or physical hardware
configuration was changed.


## Version 0.0.32: native multicore process manager

The new foreground process-tree mode starts one native ELF as a
root process and allows it to spawn independent child processes.
The same AP run queues, ownership locks, timer preemption, affinity,
migration and FPU contexts used by the earlier isolated ELF and
thread-group modes schedule the process tree. Each process has its
own code, stack, data, page tables, heap and anonymous mappings.
There are up to four process slots including the root, and at most
64 child creations in one batch. The scheduler retains its limits
of three participating APs, 20 timer slices and 256 dispatches per
managed context. The BSP continues to run the original shell and
device services. Process and thread-group modes are separate; this
is not yet a scheduler for arbitrary simultaneous multithreaded
process trees.

The executable catalog contains two immutable validated images:
image 0 is the ELF supplied to the shell command, and image 1 is
the existing /bin/hello program. Both are snapshotted before
dispatch so APs do not call the VFS. Spawn returns a positive,
boot-unique PID, or a negative error. It creates a new independently
allocated address space rather than cloning the parent's memory.
The parent PID is recorded under the scheduler lock. Preparation
failure is represented as child exit status 12 and can be waited on.

Exec replaces the caller's image while preserving PID, parent
relationship, pending signals and scheduling budget. It first
returns to kernel CR3, constructs a replacement address space,
and releases the previous image only after replacement preparation
succeeds. Failed allocation returns -12 to the original caller.
Successful exec begins at the new image's entry with a new stack,
data, zeroed FPU context, cleared TLS and RDI argument; the old
heap and anonymous pages are reclaimed. Exec does not return to
the old code.

Waitpid accepts a direct child's PID or zero for any direct child.
Flag 0 blocks, while flag 1 returns zero if matching children are
still alive. A completed child's result packs its PID in the high
32 bits and status in the low 32 bits. No matching child returns
-10. A child's resources are released before its terminal status
is published. A zombie retains only the metadata required to wait;
a successful wait reaps the slot exactly once. Generation-independent
monotonic PIDs prevent stale PID reuse during the same boot.

Signal 0 checks existence/permission. Signal 10 is a coalesced
pending notification consumed by an explicit poll syscall; it does
not invoke a user handler or interrupt a blocked wait. Signals 9
and 15 request termination at a scheduler boundary and wake a
blocked target so it can be terminated. SIGKILL takes precedence
over a pending SIGTERM. A process may signal itself or a direct
child, never an unrelated process or its parent. A normal exit
returns an unsigned byte, exceptions return 128 plus their vector,
execution budget exhaustion returns 124, and signal termination
returns 128 plus the signal number.

When a parent terminates, its uncollected direct children are adopted by
the kernel manager (parent PID zero). Already terminated children
are immediately reaped; live orphans continue until they terminate
and are then reaped automatically. The foreground command waits
for the entire process tree, not just the root. A nonzero root or
orphan exit, unreaped child, or incorrect page accounting fails the
command. Child failures explicitly collected by a parent do not
automatically fail the batch. Output is buffered per process and
collected at termination, with a bounded aggregate buffer sized
for the maximum number of creations. Scheduler locks protect
process identity, queue transitions, waits, signaling and reaping.
The previous ownership rules prevent a wakeup from dispatching a
context before its original CPU has left the address space.

Process-mode syscall additions (INT 0x80; RAX number, RDI and RSI
arguments; RAX result):

| Number | Name | Arguments / result |
| --- | --- | --- |
| 59 | spawn | catalog image, argument / PID |
| 60 | exec | catalog image, argument / error or no return |
| 61 | waitpid | PID or zero, flags 0 or 1 / packed PID/status |
| 62 | signal | PID, signal 0/9/10/15 / status |
| 63 | getppid | parent PID (zero for adopted or root) |
| 64 | poll_signal | 10 if pending, otherwise zero |
| 65 | yield | zero after reschedule |

Existing syscall 2 exits and syscall 3 returns the process PID.
The existing bounded AP memory and console syscalls remain
available. Lifecycle thread syscalls are not enabled in process
mode.

    smp start
    smp proc /tmp/mpcheck 42
    smp sched

### Acceptance

    cd kernel/independent
    python3 -B proc_smoke.py

The runner independently compiles proc_fixture.S, imports the
ELF from a disposable FAT32 USB disk, and verifies repeated
spawn/wait/reap, memory isolation, direct parent identities,
invalid executable IDs, nonblocking waits, process-slot limits,
stale PID rejection, termination permissions, pending notification
delivery, signal exit codes, fault/timeout status, exec identity
preservation, reset data/heap/SSE state, alternate image execution,
and orphan adoption. The strengthened suite also terminates a
parent waiting for a child and checks that the orphan finishes
and is reaped. Each batch checks free-page accounting and the
test checks unchanged disk and ISO hashes. Only disposable KVM
guests are used.

Limitations: the two-image catalog is a deliberately bounded
loader, not general pathname-based spawn/exec. No fork, POSIX
signal handlers or masks, asynchronous shell job control, process
groups, credentials, unrestricted driver syscalls, multicore BSP
scheduling, concurrent thread groups across independent processes,
or physical hardware qualification. The shared scheduler is an
initial AP process-tree scheduler, not a general-purpose production
process manager.

All 94 final VM acceptance/regression cases passed (five new
process-tree cases and 89 existing cases). Clean kernel and
graphical ISO builds passed. No installed-system or physical
hardware configuration was changed.


## Version 0.0.33: SMP VFS, process descriptors and pipes

The existing VFS public operations now share an acquire/release
spinlock with the AP process-mode file service. The lock serializes
RAMFS lookups, creation/removal, descriptor references, offsets,
and reads/writes. Device drivers and other direct RAMFS callers
are not converted to SMP services. The BSP remains outside the
foreground process batch. Legacy BSP VFS mutations and syscall
operations reject an active AP file session, and GhostFS sync
requires an idle AP scheduler to avoid racing a failed batch.
Lock ordering is scheduler lock then VFS lock; the VFS never
calls back into the scheduler. No VFS operation sleeps under
the lock.

Each AP process owns a four-entry descriptor table referencing
a pool of 16 shared open-file descriptions. Each description
holds the node or pipe endpoint, access flags, file offset and
reference count. Spawn inherits descriptors and their references;
therefore parent/child reads, writes and seeks share offsets.
Exec preserves the descriptor table and credentials. Closing
or terminating a process releases its descriptor references;
the underlying RAMFS reference or pipe endpoint is released
only when the last reference closes. This includes faults,
signals, timeouts and failed process preparation. The process
batch verifies that no open descriptions or pipe endpoints
remain at completion.

Pathname-based spawn and exec validate a bounded canonical
absolute path, snapshot the regular file under the VFS lock
into a per-task immutable ELF buffer, and validate the existing
native two-segment ELF64 format. The pathname can identify any
readable compatible regular file within the existing RAMFS file
size limit. This supplements the older two-image catalog API.
Exec preserves the previous image on validation or preparation
failure; successful replacement preserves PID, parent, descriptor
references, credentials and scheduling budget. The BSP does not
need to perform the pathname lookup on behalf of an AP.

Eight pipe objects provide 256-byte FIFO buffers. Anonymous pipe
creation returns a read and a write descriptor packed into one
64-bit result (read in low 32 bits, write in high 32 bits).
Named pipes have a flat /tmp/name namespace scoped to the
foreground process batch; they are not persistent RAMFS nodes,
not exported in GhostFS snapshots, and not shown in ordinary
directory listings. The name cannot collide with a regular
RAMFS entry. A process can open a named read or write endpoint
separately, and the owner can remove the name while existing
endpoints remain valid. Unnamed pipe storage is reclaimed when
the final endpoint closes. Named objects without open endpoints
are discarded at batch completion.

Pipes are explicitly nonblocking: empty read with live writers
returns -11, empty read without writers returns EOF, and writes
without readers return -32. A write of at most 256 bytes is
atomic with respect to other writes and returns -11 if there is
insufficient buffer space. Reads can be short. Applications can
retry after syscall 65 (yield); there are no pipe wait queues,
poll/select or asynchronous signal delivery. Named open does not
wait for the opposite endpoint. Inherited endpoints retain their
access rights.

Credentials are deliberately limited to two nonprivileged
identities. Each root process starts at UID 1000; it may
irreversibly drop to UID 1001. Children inherit the current UID,
and exec preserves it. Direct-child signal operations require
equal UIDs; waitpid still follows the parent relationship.
Existing RAMFS files are publicly readable but read-only to
AP processes. AP creation is exclusive and limited to flat
/tmp paths. Files created during a batch have a batch-local
owner UID, which controls new read/write opens, removal and
pathname executable loading. Named pipe opens/removal likewise
require the owner UID. Existing open descriptors are capabilities
and remain usable after a UID drop. Ownership metadata is not
persisted: at the end of a successful batch, retained regular
files revert to the pre-existing publicly readable/read-only
policy for the next batch. This is not a persistent Unix
permissions model or a multi-user isolation boundary.

Process-mode ABI (INT 0x80; RAX number; RDI, RSI, RDX arguments):

| Number | Operation | Arguments / result |
| --- | --- | --- |
| 12 | open | path, length, flags (read=1/write=2/exclusive-create=4) / fd |
| 13 | close | fd / status |
| 14 | read | fd, buffer, length / bytes |
| 15 | write | fd, buffer, length / bytes |
| 16 | seek | fd, absolute offset / offset |
| 19 | remove | path, length / status |
| 20 | type | fd / 1 regular file or 3 pipe |
| 29 | replace | fd, buffer, length / bytes |
| 66 | spawn_path | path, length, argument / PID |
| 67 | exec_path | path, length, argument / error or no return |
| 68 | pipe | packed descriptors |
| 69 | mkfifo | path, length / status |
| 70 | getuid | current UID |
| 71 | setuid | current UID or permitted drop / status |

File I/O accepts up to 256 bytes and validates all buffer ranges
before accessing them. Dynamic mappings must already be resident
and writable for reads into userspace. A pipe is not seekable
and does not support whole-file replacement. Directory open,
listing and mkdir are not exposed through the AP service.
The original BSP VFS ABI remains available outside AP batches.

    smp start
    smp proc /tmp/mpcheck 42
    smp sched

### Acceptance

    cd kernel/independent
    python3 -B vfs_mp_smoke.py

The runner independently compiles vfs_fixture.S, imports it from
a disposable FAT32 USB disk, and exercises pathname spawn and
exec, inherited descriptors and shared offsets, credential drops,
denied opens, anonymous pipe EOF/full/broken-pipe behavior,
named pipe lookup and unlink, invalid pointers, missing/malformed
executables, fault cleanup, and page accounting. Additional
cases exercise concurrent inherited writes and cross-UID signal
rejection. Each fixture checks that the disposable USB disk and
ISO hashes remain unchanged.

Limitations: foreground AP process trees only, four descriptors
per process, no dup/dup2, close-on-exec, blocking pipes, general
IPC handles, persistent ownership/mode bits, ACLs, directory
operations on APs, shared descriptor tables within thread groups,
or filesystem/device driver concurrency beyond this RAMFS service.
No physical hardware qualification or installed-system changes.

All 99 final VM acceptance/regression cases passed (five new VFS
cases and 94 existing cases). Clean kernel and graphical ISO
builds passed. No installed-system or physical hardware
configuration was changed.


## Version 0.0.34: GhostLibC and native application SDK

The independent kernel now has an initial freestanding C userspace
runtime under [sdk](sdk/README.md). It builds a static libghostc.a,
crt0.o, public C headers and standalone native ELF examples.
The SDK uses the existing two-segment x86-64 native ELF format and
INT 0x80 ABI. No host libc, Linux syscalls, dynamic linker or
host runtime libraries are linked into the applications.

The process-mode startup ABI is a 784-byte value-only structure:
a legacy 64-bit numeric argument, argument/environment counts,
six 64-byte argument slots and six 64-byte NAME=VALUE slots.
Full launch requests are copied and validated before the executable
is loaded. Counts, printable characters, terminating NULs, absolute
executable pathname, environment key syntax and duplicate keys are
checked. The kernel retains a per-process snapshot and copies it
only to validated writable user memory. New syscalls 73 and 74
accept the same packet for pathname spawn and exec, respectively;
the process manager uses a kernel-owned pathname copy and commits
the pending startup snapshot only after successful exec. A failed
exec keeps the original userspace image and its startup state.
The earlier numeric and pathname process APIs remain supported;
they inherit the existing launch metadata and update the legacy
argument, without interpreting the numeric argument as argc.

The SDK startup assembly aligns the stack for the AMD64 C calling
convention, calls the runtime, obtains the launch snapshot with
syscall 72, initializes argv/environ (both NULL-terminated), and
invokes main(int argc, char **argv). Returning from main calls exit,
which flushes linked stdio streams and invokes native exit.
The ghost_argument global exposes the legacy numeric argument.
The runtime is intended for the AP process-tree mode, not the
older BSP or thread-group syscall ABIs.

    72: startup snapshot (RDI writable buffer, RSI exact size 784)
    73: spawn packet (RDI const packet, RSI exact size 784)
    74: exec packet (RDI const packet, RSI exact size 784)

GhostLibC provides memory/string functions, a bounded first-fit heap
allocator with 16-byte alignment, splitting, coalescing, calloc
overflow checks and realloc preservation. The heap grows on demand
through syscall 41 up to the existing 128 KiB reservation limit.
Freed blocks are reused; the allocator does not shrink the reserved
heap. The kernel reclaims the entire address space on exit or exec.
The runtime is single-threaded, and allocator/stdio/errno/environment
state is not synchronized for threads.

The library includes errno-style wrappers for file open/read/write,
close, absolute seek, unlink, getpid, pipe, named pipe creation,
spawn, exec, wait, yield, UID and signal operations. The read/write
wrappers use a bounded stack bounce buffer to support ordinary C
buffers including demand-allocated heap pages. Individual operations
transfer at most 256 bytes. Standard I/O includes output buffering,
stdout/stderr, printf/fprintf (integer and string subset), puts,
fputs, putchar, file streams, fread/fwrite, flush, seek, EOF and
error checks. File output is flushed at close and normal exit.
The console output budget remains 256 bytes per process. There is
no stdin or terminal input ABI yet.

Environment variables are local C-runtime copies. getenv, setenv
and unsetenv operate on these bounded copies; modified values are
not automatically published to the kernel's saved launch snapshot.
Applications explicitly supply the desired argument and environment
packet when using ghost_spawn or ghost_exec. No global environment
service or shell expansion is implied.

Build and test:

    cd kernel/independent
    make sdk
    make sdk-examples
    python3 -B sdk_smoke.py

The native shell accepts a bounded, whitespace-separated command:

    smp start
    smp sdk /tmp/mpcheck alpha beta MODE=test USER=jd

The path becomes argv[0], subsequent tokens without an equals sign
become arguments, and tokens containing an equals sign become
environment entries. Quoting, escaping and shell expansion are not
implemented. The existing 127-character shell input limit applies.

### Acceptance

The SDK runner compiles four independent C programs through its own
Makefile and loads them from a disposable FAT32 USB image. All five
new VM cases passed: BIOS/UEFI with two and four logical CPUs and
BIOS with eight CPUs. Each repeats C runtime entry, argc/argv,
environment lookup and mutation, malformed launch rejection, heap
growth/reallocation/coalescing, alignment and overflow, memory and
string functions, formatted output, buffered file streams, pipe I/O,
spawn/wait and exec with explicit argument/environment replacement.
The child changes UID and verifies that identity survives exec.
Every batch restores the physical free-page count; the disposable
USB image and ISO hashes remain unchanged. The original TLB and
BSP ELF paths still work. Clean kernel, graphical ISO and SDK
example builds passed.

Limitations: this is an experimental C library subset, not full
ISO C/POSIX compatibility. The linker enforces one 4 KiB code
segment, one 4 KiB static data/BSS segment and the existing 4 KiB
stack. The first combined runtime example exceeded the code limit;
the examples were split into separate programs and all four now
fit. No dynamic linking, shared libraries, general stdio input,
floating-point formatting, locale, time library, threads in the
C runtime, compiler port or native on-OS compilation is implemented.
The SDK currently uses a host x86-64 GCC/binutils toolchain to build
native GhostOS executables. No installed-system or physical
hardware changes were made.

All 104 final VM acceptance/regression cases passed (five new SDK
cases and 99 existing cases). Clean kernel, graphical ISO and SDK
example builds passed. An initial UEFI graphics guest timed out
before the kernel banner; a fresh run passed both graphics cases.
The underlying firmware-stage timeout remains unexplained.


## Version 0.0.35: extended ELF and native eager dynamic linking

Legacy native ELF64 executables retain their existing two PT_LOAD
segments at 0x40000000 (RX) and 0x40004000 (RW/NX), each limited
to one page. The new extended static format uses RX at 0x40080000
and RW/NX at 0x40090000; each segment supports up to eight pages
(32 KiB) with zero-filled BSS. The existing stack, heap, anonymous
mapping and guard addresses are unchanged. Extended processes own
their image pages through the page-table lifecycle. Each page is
allocated independently, copied using its supervisor physical
alias and released on failure, exit or exec. Copy-in/out validation
checks every resident page and enforces write permissions. Extended
images are supported in isolated process mode, not the older
fixed-layout thread-group ABI.

The extended dynamic executable is ET_EXEC, with two PT_LOAD
segments and one bounded PT_DYNAMIC program header. A single
DT_NEEDED name, libghost.so, is supported. The library is an
ET_DYN object with relative RX address 0x1000 and RW address
0x10000, mapped with bias 0x400a0000. It must declare SONAME
libghost.so and cannot have dependencies. The foreground AP
process batch snapshots the library from /tmp/libghost.so before
dispatch; path spawn and exec within the batch use that immutable
snapshot. Missing or malformed libraries reject dynamic images.
The library executable and writable pages are mapped privately
per process: the shared-object file and symbols are shared in
the linking sense, not a physical RX-page cache.

The loader validates program headers, bounds, file overlap,
segment permissions, entry point, dynamic table termination and
supported tags. It accepts a bounded SysV hash table (up to 128
symbols/buckets), string table up to 4096 bytes and RELA tables.
Dynamic metadata must reside within the file-backed segments;
symbol names must terminate inside the string table. The linker
resolves defined symbols and global imports against the single
library's exports; unsupported symbol types or unresolved imports
are rejected. No section-header table is required.

Relocation types supported are R_X86_64_64, R_X86_64_GLOB_DAT,
R_X86_64_JUMP_SLOT and R_X86_64_RELATIVE. The combined executable
and library relocation plan is limited to 64 entries. Targets
must be distinct aligned 64-bit locations in the appropriate
writable segment; values must point inside a declared image
segment. Text relocations, unsupported tags/types, invalid
symbol offsets and writable executable mappings are rejected.
The loader applies relocations through physical aliases before
entering Ring 3, while the address space is inactive. All PLT
binding is eager; no runtime lazy resolver or user interpreter
is used. The replacement process image is prepared before the
old image is released, preserving existing exec failure behavior.

The published initial AP process ABI revision is 1, queried with
syscall 75. The constants in sdk/include/ghost_abi.h describe
the fixed address layout, page and segment limits. The native
INT 0x80 calling convention (RAX number/result; RDI, RSI, RDX
arguments), launch packet, earlier syscall numbers and legacy
linker script are retained. The SDK adds wide.ld, dynamic.ld,
shared.ld and example builds. These describe an explicitly
restricted native ELF ABI, not Linux ELF interoperability or
a commitment to full POSIX compatibility.

    cd kernel/independent
    make sdk-wide
    python3 -B elf_wide_smoke.py

The five final acceptance guests passed: BIOS and UEFI with two
and four CPUs, plus BIOS with eight CPUs. The runner builds
a multi-page GhostLibC C program with a 9000-byte BSS array,
a GNU-linked dynamic executable and its ET_DYN shared object.
It imports them via a disposable FAT32 USB image. It verifies
the ABI revision, cross-page buffers, zero initialization,
RELATIVE/64/GLOB_DAT/JUMP_SLOT relocations, independent
library data in parent/child processes, exec reinitialization,
missing dependencies, malformed text relocation targets,
unsupported relocations, unresolved symbols, table bounds,
overlapping file ranges and W^X/NX faults. Every batch checks
physical page accounting; the USB image and ISO remain unchanged.

Limits: 16 KiB RAMFS executable-file size, 32 KiB per extended
segment (so large file-backed segments cannot reach that limit
through current VFS), one fixed library name and load bias,
private mapped library pages, no recursive dependency graph,
ASLR, ELF interpreter, symbol versioning, weak-symbol fallback,
TLS relocations, constructors/destructors, RELRO, dlopen/dlsym,
lazy binding, generic ET_DYN PIE application loading, or native
compiler. The main executable has a fixed ET_EXEC layout.
Existing Linux-based GhostOS desktop is not replaced. No physical
hardware qualification or installed-system modification was done.

All 109 final VM acceptance/regression cases passed (five new ELF
cases and 104 existing cases). Clean kernel, graphical ISO and SDK
builds passed. An initial UEFI boot timed out before the kernel
banner; fresh firmware state passed all five final cases. The
remote connection temporarily stopped returning results, but the
complete saved regression logs were subsequently recovered and
verified. No installed-system configuration was changed.


## Version 0.0.36: shared library pages and runtime linking

Native library executable pages now use a bounded, content-addressed
cache of up to 64 physical frames. A cache lookup compares the entire
page including zero padding, not just a hash. Matching immutable RX
pages share a frame; writable/NX data pages remain private. Each cached
PTE carries a software ownership bit and holds a reference. The cache
has no independent retention reference: the last unmap frees the frame.
The cache lock serializes reference counts and physical allocation.
Inactive address-space teardown and failed mapping rollback release
these references. The process batch checks that no cache frames or
references remain at completion.

The loader supports two named library snapshots, /tmp/libghost.so and
/tmp/libextra.so. The ELF dependency graph is recursively validated,
with visiting and loaded masks to reject cycles and missing libraries.
SONAME must match the expected identity. A library may reference
exports of its transitive dependencies. The combined relocation plan
is bounded to 128 entries. Relocations into PT_DYNAMIC metadata are
rejected in addition to the previous target, permission and bounds
checks. The executable remains a fixed-address ET_EXEC image.

Library bias selection uses RDRAND when available and successful.
There are eleven slots separated by 128 KiB, starting at 0x400a0000.
Two modules receive distinct slots. Each slot has relative RX at
0x1000 and RW/NX at 0x10000, with up to 32 KiB per segment. If hardware
randomness is unavailable, placement falls back to fixed slots and
the ABI reports that randomization is inactive. The small slot count
is experimental library-only ASLR, not a strong mitigation or full
process address randomization.

An isolated native process can request one dependency graph at runtime.
Library loading returns to kernel CR3, maps and relocates the graph
while the address space is inactive, and then resumes the caller.
A failed mapping rolls back only the library region. Opening an
already loaded module returns its handle; loading a separate graph
after one is installed is rejected. Runtime symbol lookup resolves
a named export in the requested loaded module. Shared-root thread
groups do not support these operations. There is no runtime unloading;
process exit or exec releases all references.

Native AP process ABI revision 2:

    75: ABI revision (returns 2)
    76: library open (RDI name pointer, RSI byte length)
    77: symbol lookup (RDI handle, RSI name pointer, RDX byte length)
    78: library randomization status (0 inactive, 1 active)

Handles are 1 for libghost.so and 2 for libextra.so. Positive symbol
results are userspace virtual addresses. Negative results are native
errors. Existing static executable layouts and syscall numbers are
preserved; applications requiring the ABI query should accept or
explicitly target revision 2. The SDK includes ghost_dlopen and
ghost_dlsym wrappers. Library snapshots are taken before dispatch;
this is not a general filesystem-based runtime loader.

    cd kernel/independent
    make sdk-wide
    make -C sdk BUILD="$PWD/build/sdk" runtime-link-examples
    python3 -B link_smoke.py

The dedicated runner builds an independent executable and real
GNU-linked shared objects with a transitive dependency and a deliberately
cyclic variant. Five VM cases passed: BIOS/UEFI at two and four CPUs,
plus BIOS at eight CPUs. Each guest verifies missing and cyclic
dependency rejection, runtime loading and symbol lookup, invalid
handles/pointers, private writable library state, two or more shared
RX cache hits during parent/child execution, and zero outstanding
cache frames/references after exit. The suite checks page accounting
and unchanged disposable media/ISO hashes. Across the five recorded
guest configurations, 60 samples reported hardware randomization.
The prior extended-ELF acceptance suite also passed all five cases.

Limitations: two allowlisted libraries, one runtime graph per isolated
process, no dlclose, no general library search path, no full process
ASLR, no lazy binding, no native thread-group dynamic loading, no
persistent page cache, and no physical hardware qualification.
The existing installed Linux-based GhostOS system is unchanged.

All 114 final VM acceptance/regression cases passed (five new runtime
linker cases and 109 existing cases). Clean kernel, graphical ISO,
SDK and runtime-linker fixture builds passed. Initial UEFI keyboard
and USB HID guests timed out before the kernel banner; both suites
passed on fresh runs. The underlying firmware-stage timeouts remain
unexplained. No installed-system configuration was changed.


## Version 0.0.37: advanced virtual memory and process isolation

The AP process manager accepts native position-independent ET_DYN
executables with an entry point, two relative PT_LOAD segments and
a validated dynamic table. Eager relocation applies the selected
executable bias. A second user page table expands the mapped
address-space window to 4 MiB. The existing library and legacy
layouts remain separate.

PIE processes select executable bias from eight 128 KiB slots
starting at 0x40200000, a 128 KiB heap from six slots starting at
0x40300000, and a stack from eight 32 KiB slots starting at
0x403c0000. The selections use RDRAND when available; otherwise
they fall back to deterministic first slots. This is limited-entropy
ASLR, not unrestricted process randomization. Legacy executables
retain fixed layout compatibility, including their original
one-page stack. Fork preserves the parent's virtual addresses.
Exec creates a fresh image and independently selects its layout.

PIE stack growth starts with one resident page and permits three
additional pages, for a total of 16 KiB. A nonpresent user write
may grow the stack by exactly one adjacent page when its address
is at most 128 bytes below the saved user RSP. Other faults,
including attempts to skip a page or exceed the stack limit,
terminate the process. Unmapped guard space separates stacks and
other layout regions.

Fork runs on kernel CR3 after the parent leaves userspace. The
child inherits descriptors, credentials, startup state, registers,
FPU state and library metadata. Its return value is zero, while
the parent receives the child PID. Legacy fixed code/data and the
initial stack page are copied eagerly; extended executable/data
pages, grown stack pages and populated heap/private mapping pages
use reference-counted mappings. Private writable pages become
read-only COW in both address spaces. A write allocates a private
frame and copies the previous contents before releasing the old
reference. Immutable RX pages remain read-only; cached library
pages retain their existing cache references. Unpopulated demand
reservations are inherited. Explicit shared anonymous pages
remain shared across fork. The existing process slot, creation
and scheduling limits remain in effect.

A bounded reference table tracks up to 512 mutable or shared
frames. Reference changes and final frame reclamation are
serialized. A failed fork destroys the partially built child;
the parent's converted COW mappings remain semantically valid.
CR3 switches and local invalidation prevent stale writable TLB
entries. This mechanism relies on exclusive address-space
execution; shared-root thread groups are not supported by fork.

The mapping API creates eager private snapshots of readable VFS
regular files (nonempty, at most 16 KiB). The final page is
zero-padded. Changes to a snapshot never write back to the file;
the mapping remains valid after removal of the original file.
There is no file page cache, lazy file I/O or shared file writeback.
Anonymous shared mappings allocate reference-counted resident
pages, inherited only through fork. They can be unmapped by either
process without destroying the other's reference. There are no
named shared-memory objects or independent-process attachment API.

mprotect accepts whole reserved anonymous or private-file mapping
ranges, with NONE (0), READ (1) and RW (3). NONE removes user
access while retaining the backing frame and ownership. Read-only
permissions apply even to unpopulated demand reservations and COW
faults. Existing COW mappings retain read-only PTEs when restored
to RW until a user write resolves the COW fault. Permissions never
grant executable access. Protection changes are local to the
calling address space, and neither code, heap nor stack permissions
are exposed through this API.

Kernel copy-in/out validates resident user PTEs, including their
user and write bits. Kernel copy-out does not automatically resolve
COW or demand faults: applications must make destination pages
resident and writable before passing them to a syscall.

Native AP process ABI revision 3:
    79: protect mapping (RDI address, RSI page count, RDX protection)
    80: map private file snapshot (RDI path, RSI path length)
    81: map shared anonymous pages (RDI page count)
    82: fork (parent receives PID; child receives zero)

The SDK supplies ghost_mprotect, ghost_map_file, ghost_map_shared
and ghost_fork. The allocator obtains its heap base from the
kernel on first use. A separate PIC library build supports
position-independent GhostLibC applications. The SDK produces
a native ET_DYN executable with GNU ld shared-object output,
an explicit entry point and no host interpreter or runtime.

    cd kernel/independent
    python3 -B isolation_smoke.py

Five strengthened acceptance cases passed under BIOS/UEFI with
two and four CPUs, plus BIOS with eight CPUs. Each guest repeatedly
loads a relocated native C executable and verifies differing
executable, heap and stack addresses; relative relocation; stack
growth and overflow; simultaneous parent/child private writes;
shared memory visibility; read-only and no-access protection;
private file snapshot retention after unlink; fork return values
and wait status; and exact physical-page reclamation. The runner
also builds and executes a PIC GhostLibC heap/string example.
No physical hardware or installed-system configuration is changed.

Limits: legacy fixed pages remain eagerly copied; ASLR has small
bounded slot counts and applies to opt-in PIE images; file maps are
private eager snapshots; shared memory is inherited only by fork;
mprotect does not cover arbitrary image/heap/stack mappings; no
shared-root multithreaded fork, file-backed demand paging, swap,
general userfault handling or production security qualification.

All 119 final VM acceptance/regression cases passed (five new
isolation cases and 114 existing cases). Clean kernel, graphical
ISO, SDK and PIC SDK builds passed. Complete regression logs
were recovered after a remote connection delay.


## Version 0.0.38: demand file mappings and kernel memory services

The initial file mapping API (80) remains eager for compatibility.
Syscall 83 creates a private file snapshot with nonpresent PTEs.
The VFS reads and validates the whole nonempty regular file (up to
16 KiB) before creating the mapping. Each backing page is zero-padded
and retained by the existing content-addressed immutable-page cache.
No user mapping is present until the first access. A read fault maps
the cached frame read-only/NX; a write fault copies its contents into
a private writable/NX frame. Both read-first and write-first faults
preserve the snapshot contents. Protection changes also apply to
unpopulated mappings. Unmapping a never-accessed snapshot releases
its cache reference, as do exit and exec. Fork retains even nonpresent
snapshot references. Identical file pages and immutable executable
pages may share physical backing, but file PTEs never grant execute
permission. The existing RX cache counters now include file snapshots.

This is demand mapping of immutable in-memory snapshots, not
on-demand VFS or block-device I/O. The existing 64-frame cache has
no independent retention reference, so its final unmap immediately
reclaims a frame. No writeback, disk-backed eviction or swap is
implemented. Cache exhaustion returns a bounded allocation error.

Named shared anonymous memory supports eight objects per foreground
process batch. Names contain 1 to 31 ASCII alphanumeric, underscore
or hyphen characters. An exclusive create requests one to four pages;
opening an existing name uses a zero page count. Each object records
the creator's UID and holds a reference to each zero-initialized
frame. Only equal-UID processes may attach or unlink. Independently
spawned processes can map the same object at different virtual
addresses; fork inherits mapped pages. Unlink releases the name's
references immediately but does not invalidate existing mappings.
An unlinked name can be recreated as a new independent object.
The batch manager removes remaining names before checking physical
page accounting. All references are reclaimed once the name and
mappings have been released. This is a batch-local namespace, not
persistent POSIX shm_open or a global multi-user service.

The kernel now provides small-object allocation with five size
classes (32, 64, 128, 256, 512 bytes) and up to 32 slab backing
pages. External bitmaps track object allocation, rather than using
untrusted object contents for free-list links. Objects are zeroed
on allocation and release; misaligned and currently unallocated
objects are rejected. An empty slab releases its physical page.
A lock serializes slab operations. Named-memory metadata uses
this allocator. The boot self-test exercises slab rollover,
reuse, alignment, invalid frees, zeroing, every size class and
complete page reclamation.

The first-GiB physical allocator now tracks two zones:
LOW covers eligible RAM from 16 MiB to below 64 MiB, NORMAL covers
64 MiB to below 1 GiB. Reserved pages remain excluded. The new
zone-specific allocation API and counters coexist with the old
lowest-available-page allocator; existing device allocations are
not migrated. These are allocation ranges, not DMA capability
guarantees. Pressure telemetry returns 0 for at least 64 free
pages, 1 for 16 to 63, and 2 for fewer than 16. Empty slabs and
unreferenced cache pages are reclaimed immediately; no background
reclaimer, OOM policy, swapping or emergency allocation reserve
is present.

Native AP process ABI revision 4:
    83: demand-map private file (RDI path, RSI length)
    84: named shared map (RDI name, RSI length, RDX create pages or 0)
    85: named unlink (RDI name, RSI length)
    86: memory stats (RDI selector: 0 LOW free, 1 NORMAL free, 2 pressure)

The SDK supplies ghost_map_file_lazy, ghost_named_map,
ghost_named_unlink and ghost_memory_stat. Mappings use the existing
page-count-based unmap syscall 43. The caller tracks the mapping
length. The legacy eager file mapping and earlier syscall numbers
remain unchanged.

    cd kernel/independent
    python3 -B memory_next_smoke.py

The acceptance fixture tests independent process attachment,
cross-UID denial, exclusive create, invalid names and sizes,
unlink with live mappings, name retention without mappings,
automatic batch cleanup, cached nonresident file snapshots,
read-first/write-first COW, fork of an unpopulated snapshot,
protection and exact free-page restoration. It also checks
cache hits and zero outstanding cache references at batch end.
Boot tests exercise the slab and zone self-tests.

Limits: the loader's cache is bounded and in-memory only,
the shared namespace is limited to a foreground batch, memory
pressure is telemetry rather than a reclaim scheduler, and
physical memory remains limited to the first-GiB identity mapping.
SMEP, SMAP and kernel ASLR have not been enabled; they require
a separate audit of privileged user-memory access and boot
relocation. No installed-system configuration or physical
hardware validation is involved.

All 124 final VM acceptance/regression cases passed (five new
memory-service cases and 119 existing cases). Clean kernel,
graphical ISO, SDK and PIC SDK builds passed. An initial UEFI
process-manager guest stopped before the kernel banner; a fresh
run passed all five process-manager cases. The firmware-stage
timeout remains unexplained. No installed-system configuration
was changed.


## Version 0.0.39: supervisor execution and access protection

The BSP enables CR4.SMEP (bit 20) and CR4.SMAP (bit 21) after
installing protected page tables. APs independently detect CPUID
leaf 7 features and enable the supported bits before publishing
their online state. Unsupported features remain disabled. Existing
write protection, NX and the supervisor-only identity mapping
remain in place. CPU status reports each online CPU's protection
mask. Syscall 87 reports live SMEP/SMAP bits (0/1) and the live
alignment-check flag (bit 2, expected clear in supervisor code).

The audited syscall data paths no longer directly dereference user
virtual addresses. Bounded copy helpers walk the active CR3's
kernel-owned page tables in the native 4 MiB user aperture.
They require present/user bits at every level and writable bits
at every level for copy-out, reject huge-page ancestors and
invalid physical backing, and validate the entire range before
copying. Only the immutable zero page may be read below the
allocator's physical range. Transfers use supervisor identity
aliases rather than opening an SMAP access window. The original
per-service range and permission checks remain in force.
The scheduler's exclusive-address-space and fixed shared-root
rules keep mappings stable during copies. Concurrent userspace
writers can still modify shared contents; the helpers are not
transactional snapshots across concurrent writers.

VFS, startup packets, library names, output, GUI, network buffers,
futex reads and thread-stack initialization use the checked paths.
The syscall and interrupt/exception assembly paths that invoke C
clear the live AC flag without modifying the saved user return
frame, using a flags mask valid even on CPUs without SMAP.
Userspace AC must not remain set while kernel C executes.
No STAC access window is used.

Native AP process ABI revision 5 retains the existing syscall
numbers and adds 87 (CPU protection mask). The SDK publishes
GHOST_ABI_CPU_PROTECTION. CPU masks 0 through 3 indicate enabled
features; bit 2 is diagnostic for unexpected live AC.

    cd kernel/independent
    python3 -B security_smoke.py
    python3 -B protection_fault_smoke.py

Eight feature-matrix tests passed: BIOS and UEFI with two and four
CPUs, BIOS with eight CPUs, and three BIOS two-CPU variants with
one or both protections disabled. They verify the recorded mask
on each online CPU, live syscall flags after setting userspace AC,
cross-page read/write buffers, invalid and overflowing ranges,
supervisor and MMIO pointers, and rejection of a protected second
page without a partial copy. Four additional dedicated fault
guests deliberately execute or read a user page from supervisor
mode. BIOS and UEFI observe a present instruction-fetch page fault
(error 17) for SMEP and a present data-read fault (error 1) for SMAP.
These fault variants are only test images; they are never invoked
by the normal boot image. All tests use disposable virtual machines.

Limits: the supervisor identity alias remains part of the
kernel's trusted computing base. Copy helpers rely on kernel-owned
page tables and the existing address-space lifetime rules.
These mitigations do not constitute a formal security proof.
Kernel address-space randomization, higher-half relocation,
speculative execution mitigations, IOMMU protection and physical
hardware qualification remain outside this milestone.

All 136 final VM acceptance/regression cases passed (12 new
supervisor-protection cases and 124 prior cases). The clean kernel,
graphical ISO and SDK builds passed. The first UEFI scheduler, VM
and isolation guests stopped before the kernel banner; fresh
runs passed all cases. Firmware-stage timeout causes remain
unconfirmed. No installed-system configuration was modified.


## Version 0.0.40: guarded kernel stacks and corruption detection

The boot stack, four kernel-worker stacks, seven AP scheduler stacks,
the BSP and seven AP Ring 3 entry stacks, and eight double-fault
emergency stacks each have a dedicated unmapped 4 KiB guard page
below their usable space. These low-memory mappings are installed
before AP startup and remain shared across address spaces. The
existing stack-boundary sentinels remain in place.

The BSP installs its TSS before loading the IDT; APs install their
own TSS before being published online. IDT vector 8 selects IST1,
which points to a private 8 KiB emergency stack for each CPU.
The double-fault path reports the fault and stops rather than
attempting unsafe continuation. Early bootstrap and AP trampoline
fault recovery before TSS installation remains limited.

The entire IDT occupies a dedicated aligned 4 KiB page. After
initialization it becomes supervisor read-only/NX. Kernel C builds
use GCC -fstack-protector-strong with a global guard; the guard
is initialized before entering instrumented code, using RDRAND
when available and a deterministic fallback otherwise. The guard
word occupies its own read-only/NX page in normal builds. A mismatch
stops the kernel. Userspace client objects and the shared freestanding
string object are deliberately excluded from kernel instrumentation.
The entry function itself is excluded so it can initialize the guard.
There is no claim of cryptographic protection on CPUs without RDRAND.

A boot-time allocator integrity audit checks eligible/allocated
page bitmaps, zone free counters, slab class and bitmap bounds,
allocated-object counts and duplicate slab backing frames. It
does not scan arbitrary objects or prove the absence of corruption.

The dedicated fault images test a write into the boot guard, a
write into the protected IDT, a deliberately changed compiler
canary, and a double fault with the current RSP inside an unmapped
guard. The canary-test-only build deliberately leaves the guard
word writable for controlled mismatch injection. All variants
are disposable guest images and never execute during normal boot.

    python3 -B stack_fault_smoke.py
    bash elf_fuzz.sh

The host-only fuzz harness uses Clang libFuzzer, ASan and UBSan.
It seeds static, PIE, dynamic and recursive-library ELF images,
including a cyclic graph, and checks accepted relocation plans
for aligned unique targets and image-contained target/value
addresses. A bounded 20,000-run session completed without a
sanitizer finding. Inputs are parsed, never executed. This
does not prove the ELF loader secure against all malformed inputs.

### Higher-half execution and boot-time kernel ASLR

The Multiboot2 entry remains low, but the linked kernel executes in the
higher half. Physical load addresses and kernel virtual addresses are
separate. A build-time relocation manifest validates supported absolute
relocations, checks bounds and overlap, and rejects unsupported or
cross-domain PC-relative relocations. The bootstrap applies a slide to
these sites before entering long mode. The linked relocation sections
are removed for GRUB compatibility after manifest generation.

RDRAND selects one of 256 2 MiB-aligned virtual slides. With no usable
hardware randomness the kernel deliberately falls back to zero slide;
this is not randomized boot. The effective entropy is at most eight bits,
not a claim of production-strength KASLR. Physical loading remains fixed.

Each process root shares the supervisor-only higher-half mapping. High
text is RX, rodata is RO/NX, data is RW/NX, and the low aliases of the
loaded image are RO/NX. Ring 3 self-tests exercise actual relocated
kernel addresses and reject read and write access. The runtime base is
stored in a protected page. Low physical mappings remain necessary for
the bootstrap, page allocator and certain device operations; this is
not full removal of identity mapping or hardware-backed DMA isolation.
Static DMA buffers and page-table roots now use explicit physical
address conversion; MMIO virtual pointers are not converted.

    python3 -B kaslr_smoke.py
    python3 -B stack_fault_smoke.py
    bash smoke.sh
    python3 -B protection_fault_smoke.py

The KASLR suite passed three randomized boots and one no-RDRAND boot
in each of BIOS and UEFI, checking the actual instruction pointer and
consistent relocated offset. Fourteen dedicated fault cases passed in
BIOS and UEFI, including the guard, IDT, canary, double-fault stack,
protected layout page and low-alias write/execute tests. Selected BIOS
and UEFI SMP (four CPUs), NVMe/AHCI, VirtIO networking, xHCI USB and HDA
audio regressions passed with relocated pointers. The twelve ordinary
boot/panic/W^X/null-page cases and four SMEP/SMAP fault cases also passed
under BIOS and UEFI.
An earlier fixed-layout UEFI guest timed out before the kernel banner;
firmware startup remains a possible source of test flakiness.

This is experimental kernel hardening, not a security certification.
The stack canary is global, the entropy fallback is deterministic,
allocator auditing is limited, and only the double-fault handler has a
separate hardened IST. Other exception stacks, physical hardware,
complete release validation and the Linux-to-native transition remain
future work. No installed-system configuration was modified.


## Version 0.0.41: allocator memory safety and emergency stacks

- Slab objects have 32-byte redzones on both sides, including unused
  bytes between the requested size and the size-class boundary. The
  allocator checks redzones, free-slot poison, size and ownership metadata
  before allocation/free and during allocator audits. Payloads are zeroed
  before reuse. Interior pointers and double frees are rejected.
- Freed physical pages are poisoned and checked before reuse; a separate
  ownership bitmap prevents ordinary physical_free from releasing slab
  backing pages. Runtime audits check ownership/accounting consistency
  at completed SMP batches in addition to boot self-tests.
- Each supported CPU has independent, guard-protected 8 KiB IST stacks
  for double fault (IST1), NMI (IST2), and machine check (IST3). These
  vectors enter the fatal kernel path instead of the user fault path.
- The memory_fault_smoke.py suite verifies underflow, overflow within a
  size class, slab/page stale writes before reuse, and synthetic NMI and
  machine-check entry with a deliberately unusable interrupted stack.
  Synthetic vector tests do not reproduce actual hardware machine checks.

Validation: make check and ISO build; 12 memory/IST fault cases and 14
existing stack/alias fault cases across BIOS and UEFI; 4-CPU BIOS/UEFI
memory and security suites, plus 8-CPU BIOS memory workload; 20,000 ELF
fuzz runs. Eight KASLR boot cases passed, with one UEFI timeout
requiring a retry. One UEFI SMP guest timed out before the kernel banner
and passed on retry. Poisoning detects changed patterns at validation points,
not every invalid access: read-only UAF, stale pointers after reallocation,
and writes restoring the expected pattern can evade detection. This is
not KASAN, full memory safety, or a global SMP panic rendezvous. Guard
pages and redzones reduce usable allocation density; page poisoning adds
work on free/reuse. Physical-machine testing remains pending.


## Optional compiler-instrumented heap sanitizer

The normal kernel remains uninstrumented. Build the diagnostic variant
in a separate output directory; do not mix sanitized and ordinary objects:

    make KASAN=1 BUILD=build/kasan iso
    python3 -B kasan_smoke.py

GCC kernel-address instrumentation emits out-of-line read/write checks
for native C kernel code. The runtime and allocator are intentionally
uninstrumented to avoid recursion and allow poison bookkeeping; the
kernel's string routines are built separately from userspace and checked.
A compact per-frame ownership state and 1:8 slab shadow track allocated,
freed and partially addressable heap objects. Invalid reads/writes stop
with operation, address, access size and caller PC. Existing allocator
poisoning remains enabled. This is a heap-domain KASAN implementation,
not full Linux-style KASAN: stack/global instrumentation is disabled;
untracked addresses, assembly, DMA, accesses after valid reallocation
and certain compiler-elided accesses are outside its coverage. The
sanitizer is a debugging tool, not a substitute for memory safety.

Validation on GCC 16: 12 BIOS/UEFI cases (normal, stale slab/physical-page
reads, underflow, overflow, partial-granule wide write); six 4-CPU
BIOS/UEFI memory/security workloads; 12 ordinary non-sanitized smoke
cases. No hosted sanitizer library is linked. Physical execution has
not yet been tested.

## Bare-metal core diagnostic image

    make KASAN=1 BUILD=build/kasan baremetal-iso
    python3 -B baremetal_smoke.py

The resulting build/kasan/ghost-baremetal.iso is a restricted diagnostic
image, not an installer. It tests the bootstrap, CPU mode, IDT, allocator,
paging, timer, scheduler, user isolation and VM, then halts. It does not
enter the normal shell or initialize storage/network/USB drivers. It
uses the firmware framebuffer if available and serial output as fallback.
The expected terminal marker is GHOST_NATIVE_BAREMETAL_CORE_OK followed
by CORE TEST ONLY - REBOOT TO RETURN. BIOS and UEFI QEMU framebuffer
boots both reached the marker. This does not establish physical-machine
compatibility; the actual diagnostic boot still requires a separate
boot medium and local access. Do not install it over the working system.
No physical boot, installer, partition modification or Secure Boot
configuration change was performed. Additional hardware/device, recovery,
security and release testing is required before production deployment.

## Allocator optimization and reproducible performance checks

The allocator uses 64-bit eligible/used/poisoned/slab-owner bitmaps and a
per-zone first-free-word hint. Allocation retains lowest-address order and
low-zone preference. The hint advances over full words and rewinds on
free; the integrity audit independently verifies it. The audit counts
bits using portable SWAR operations, without requiring optional POPCNT.
Bulk page fill, poison comparison and slab redzone checks use bounded
x86-64 string operations; every byte is still initialized or verified.
The existing lock order, zeroing, poison patterns, ownership checks,
redzones and optional heap KASAN remain in place.

Benchmark the current build with:

    make BUILD=build/optimized build/optimized/ghost-native-membench.iso
    python3 -B allocator_bench.py <baseline-iso> build/optimized/ghost-native-membench.iso
    python3 -B allocator_stress.py

For a comparable baseline, use parent commit e7c8ca2d with only the
GHOST_TEST_MEMBENCH kernel.c harness from this change applied. Build its
membench ISO in a separate output directory. The benchmark performs eight
batches of 1024 page allocations/frees, 128 integrity audits, and 64
batches of 130 24-byte slab allocations/frees. It measures serialized
TSC intervals inside a single-vCPU 128 MiB KVM guest, alternating image
order, seven runs per image, and verifies image hashes. On the Ryzen 3
7320U development host the final measured medians (guest TSC ticks) were:

| Operation | Baseline | Optimized | Speedup |
| --- | ---: | ---: | ---: |
| Page allocation/free | 23,246,664 | 8,950,392 | 2.60x |
| Integrity audit | 168,292,632 | 5,990,136 | 28.09x |
| Slab allocation/free | 123,078,672 | 52,732,608 | 2.33x |

These microbenchmarks are not bare-metal throughput, whole-OS speed,
power or boot-time measurements; host scheduling can affect TSC intervals.
The stress image exhausts the low zone, verifies normal-zone fallback,
frees every third frame in reverse order, verifies lowest-first zeroed
reuse, and checks accounting and surviving frame contents. Both regular
and heap-KASAN variants pass the stress test in BIOS and UEFI. Full
stack/global KASAN and physical-machine testing remain separate tasks.

Regression checkpoint: 12 ordinary boot/fault cases, 12 allocator/IST
fault cases, 12 heap-KASAN cases, four exhaustion/fragmentation cases,
seven selected 4/8-CPU memory/security workloads, eight KASLR boot cases,
14 stack/alias protection cases and two restricted diagnostic image
boots passed. Two UEFI cases timed out on their first attempt and passed
on retry; the underlying timeout cause has not been established. The
host ELF sanitizer fuzz harness completed 20,000 runs.

## Runtime optimization checkpoint

The runtime update retains the existing security and crash-consistency
policies. The BSP round-robin scheduler selects the next runnable thread
from a ready bitmap, preserving wraparound order, stack checks, and
interrupt state. The SMP interrupt/dispatch CPU lookup uses RDTSCP and
privileged TSC_AUX only when every CPU supports and has initialized it;
otherwise the original CPUID/APIC lookup is used. No FPU state saves,
TLB invalidations, or address-space ownership checks were removed.
Page-table creation allocates four frames under one allocator lock.
Checked user-copy walks reuse the active CR3 for the duration of the
copy, but retain the complete prevalidation and per-page permission
walks. There is no PCID, lazy TLB, or per-CPU page magazine yet.

RAMFS caches positive name lookups under the existing VFS serialization;
every hit revalidates node validity, parent, and name, including after
node reuse. GhostFS uses a shared immutable IEEE CRC32 lookup table
(the on-disk polynomial is unchanged). VirtIO transfers at most 32
sectors in a bounded bounce buffer; 520-sector snapshots need 17 payload
requests instead of 520. Header invalidation, payload flush, commit
publication and final flush are unchanged. The framebuffer uses bounded
integer clipping and bulk 32-bit CPU fills/copies; this is software
acceleration, not a GPU driver. No disk cache bypasses integrity checks.

### Reproducible runtime benchmarks

    make BUILD=build/optimized build/optimized/ghost-native-runtimebench.iso
    python3 -B runtime_bench.py <baseline-runtimebench-iso> build/optimized/ghost-native-runtimebench.iso
    make BUILD=build/optimized iso
    python3 -B io_bench.py <baseline-native-iso> build/optimized/ghost-native.iso

For the runtime baseline use commit 0b3622a with only the
GHOST_TEST_RUNTIMEBENCH kernel.c harness from this update applied.
For the I/O baseline use its normal native ISO. Each comparator uses
seven alternating paired BIOS/KVM runs by default, verifies ISO hashes,
and does not attach host disks or a network. The runtime benchmark
measures serialized guest TSC intervals for 32 CRCs of 266240 bytes,
2048 page-table create/destroy pairs, and 100000 single-runnable yields.
The I/O benchmark measures host wall time to the shell prompt and four
commits on a fresh temporary VirtIO image, including command overhead.

| Metric | Before | After | Speedup |
| --- | ---: | ---: | ---: |
| CRC32 (guest TSC ticks) | 188249400 | 39953952 | 4.71x |
| Page tables (guest TSC ticks) | 13616856 | 13612320 | 1.00x |
| Single-runnable yield (guest TSC ticks) | 2538504 | 1637376 | 1.55x |
| Four commits (host ms) | 102.43 | 10.33 | 9.92x |
| BIOS boot to shell (host ms) | 1668.49 | 1661.14 | 1.00x |

Measured on Ryzen 3 7320U using QEMU/KVM. These are microbenchmarks and
VM wall-clock observations, not physical throughput or power metrics.
Single-runnable yield is not a full inter-thread context switch. No
material boot speedup or single-CPU page-table speedup is established.
Full context-switch latency, IRQ latency, framebuffer throughput and
energy use have not yet been benchmarked. Per-CPU allocator caches,
PCID/TLB policy, boot test restructuring, CPU idle/power-state policy
and GPU acceleration remain pending; existing AP halt behavior is kept.

Validation: 12 standard boot/fault cases, 12 allocator/IST corruption
cases, 12 heap-KASAN cases, 12 storage persistence/recovery cases, two
RAMFS cache identity cases, two graphics interaction cases, seven
4/8-CPU memory/security workloads, four SMP VFS/VM workloads, one
RDTSCP-disabled SMP test (ten work batches and reboot), and two core
diagnostic boots passed. Two standard UEFI runs timed out before the
kernel banner; all standard cases passed across the initial and isolated
retry runs. The timeout cause remains unconfirmed. No bare-metal or
installed-system modifications were performed.

## Multicore allocation, scheduler and idle checkpoint

Page-table batches now use eight-entry AP-local, non-reserving free-frame
magazines. Batch release validates the whole list (including duplicates,
ownership and alignment) before changing any frame. Cached addresses are
only candidates: the global allocator lock and eligible/used bitmaps
remain authoritative, stale candidates are discarded, and every reused
page still passes poison validation and zeroing. The BSP and explicit
zone allocation retain their original lowest-first policy. No memory is
hidden from availability or pressure accounting, and the audit validates
cache bounds. The allocator is not lock-free; this phase reduces batch
release lock acquisitions and improves reuse locality.

The multicore scheduler publishes an affinity-aware ready-CPU bitmap
under its existing queue lock. APs skip that lock when the bitmap says
there is no eligible work. A sequentially consistent publish/recheck
handshake, dedicated kernel-only wake IPI (0x54), and STI;HLT;CLI allow
otherwise spinning APs to sleep even while a batch is active. Queue
ownership, affinity, migration, FPU context, TLB invalidations and
fault cleanup remain intact. The separate 0x55 latency vector does not
alter the legacy work-queue interrupt counters. CPU idle and dispatch
counters are diagnostic, not hardware power-state residency readings.
No CPU frequency, voltage, firmware or physical C-state policy changed.

At the native shell, after `smp start`:

    smp perf
    smp latency

The latter measures 64 IPI round trips per AP, using serialized BSP TSC
intervals from send through acknowledgement. The reported min/mean/max
include delivery, handler, host scheduling and acknowledgement overhead;
this is not a calibrated one-way hardware interrupt latency measurement.

### Multicore performance and regression benchmark

    make BUILD=build/final iso
    python3 -B smp_perf.py <baseline-native-iso> build/final/ghost-native.iso

Baseline: commit 59dbf28. Five alternating BIOS/KVM paired runs, four
vCPUs, 128 MiB, five identical `smp user` batches per run. QEMU process
CPU time uses /proc/PID/stat utime+stime. Median wall time was
394.587199 ms before and 392.428097 ms after (0.5% less); median process
CPU clock ticks were 141 before and 81 after (42.6% less). These are VM
measurements, not physical energy savings. Additional candidate-only
2/4/8-vCPU checks exercise AP page-table reuse, IPI acknowledgement,
idle wakeups, TLB remap/unmap, repeated work batches and exact free-page
accounting. The 4-vCPU BIOS runs recorded 20-24 cache hits per trial;
the 8-vCPU BIOS run recorded 47. This workload does not isolate allocator
or lock-contention latency. A representative UEFI 4-vCPU latency run
reported min/mean/max TSC ticks of 20040/21283/64104, 20136/21641/71376,
and 15312/15958/46680 on APs 1, 2 and 3. Physical hardware measurements,
BSP power management, exclusive lock-free page magazines and general
scheduler scalability beyond the existing task/CPU limits remain pending.

Final regression checkpoint: 13 selected BIOS/UEFI 4/8-CPU memory,
security, VM, VFS and lifecycle cases; 12 ordinary boot/fault cases;
12 heap-KASAN cases; four zone exhaustion/fragmentation cases; 12
allocator/IST corruption cases; and one RDTSCP-disabled SMP reboot
case passed. The final performance harness passed five paired BIOS
trials and three additional topology/firmware trials. One preliminary
UEFI run timed out before the kernel banner; its final-build case
passed. No installed-system modifications were performed.

## Independent runqueues, bounded idle waits and experimental CPU features

Each AP now has a cache-line-aligned runqueue with its own lock and
published eligibility mask. Consumers acquire task ownership before
removing an entry, then release the queue lock before taking the shared
process/lifecycle lock. Producers use lifecycle -> queue lock ordering.
The BSP's queued-then-owned deadlock check retains its ordering guarantee.
Affinity, migration, FPU state, page-table ownership and wakeup IPIs
remain in place. This is not a wholly lock-free scheduler; lifecycle,
wait graphs, credentials and global accounting remain serialized.

At the shell, short bursts of polling are followed by an approximately
1 ms PIT channel-0 one-shot interrupt and HLT. Idle-only interrupts have
separate counters and do not advance the scheduler clock. IRQ0 is
masked again and periodic configuration restored before returning to
normal work. This reduces shell idle spinning; UART, USB and network
polling still need periodic service, and active BSP scheduling retains
its existing 100 Hz PIT ticks. AP dispatch retains one-shot LAPIC timers.
This is not a general tickless timekeeping implementation.

`acpi power` reports CPU feature bits, invariant TSC, nominal frequency
when CPUID supplies it, legacy FADT C2/C3 latency values and idle/tick
counters. It performs no frequency/voltage writes, AML evaluation or
ACPI deep idle transitions. The restricted hardware diagnostic ISO also
reports capabilities, without initializing storage or network drivers.

The ordinary build leaves both experimental features below disabled.
Use distinct, fresh build directories for different feature combinations:

    make BUILD=build/final iso
    make MAGAZINE=1 PCID=1 BUILD=build/magazine iso
    make MAGAZINE=1 PCID=1 KASAN=1 BUILD=build/magasan iso

MAGAZINE reserves eight normal-zone physical frames (32 KiB) per AP at
SMP startup only when at least 64 ordinary normal-zone frames remain.
Four-frame page-table allocations and releases use CAS on packed slot
states (free/live/retiring) without the global allocator lock. Release
poisons before publishing free; reuse checks poison and zeroes frames.
General frees reject these frames and the global bitmap keeps them
reserved. Cross-CPU table destruction returns to the original magazine;
ordinary extra tables and exhaustion use the global allocator. The
reserve is not pressure-reclaimable and is deliberately excluded from
ordinary free-page accounting. `smp perf` reports reserve/free/hits/misses
per AP. Maximum reserve is 224 KiB for seven APs; this is a restricted
page-table pool, not a general-purpose lock-free physical allocator.

PCID=1 conditionally enables CR4.PCIDE on each CPU when CPUID advertises
support and the aligned kernel root is active. PCID 0 is exclusively
reserved for the kernel root and retained on user exit. PCID 1 is
flushed on every user entry, including migration and shared threads.
The CR3 address checks mask the context tag, and all current mapping
invalidations are retained. No per-process persistent PCID cache, no
recycled-PCID no-flush path, and no global PTEs are introduced. The
experimental boot self-test checks 32 root creation/entry/exit/recycling
cycles and actual CR3 tags. The Ryzen 3 7320U host does not advertise
PCID or INVPCID; KVM and TCG cannot validate the enabled path here.
Therefore the option remains off by default. Test actual support on a
suitable host with `idle_perf.py --require-pcid` before enabling it by
default. Current tests establish only the unsupported-CPU fallback.

### Reproduction and host baseline

    python3 -B idle_perf.py <e0dc8c4-native-iso> build/final/ghost-native.iso --magazine build/magazine/ghost-native.iso
    python3 -B host_power_baseline.py

Five alternating BIOS paired runs (one vCPU, 128 MiB, two-second idle
intervals) on Ryzen 3 7320U gave median QEMU process CPU time 199 -> 11
clock ticks (100 ticks/sec, 94.5% reduction), and median serial `uname`
round trip 0.798 -> 1.900 ms. The added approximately 1.1 ms command
latency is an explicit tradeoff, not a speedup. Scheduler ticks remained
unchanged during idle-only wakes. The harness checks long UART commands,
ELF execution, accounting, magazine restoration and remote TLB
invalidation on additional 2/4/8-vCPU boots. These are VM CPU time
observations, not physical energy measurements.

Read-only Linux host baseline: Ryzen 3 7320U, amd-pstate-epp driver,
performance governor/EPP, firmware-reported 425178..4151730 kHz,
acpi_idle with C1/C2/C3 exit latencies 1/18/350 us. Linux is still the
installed kernel; these values do not establish GhostKernel frequency
control or physical idle residency. No external boot drive was present.
Actual native boot, ACPI AML/_CST/_PSS/_CPC integration, hardware-specific
frequency/deep-idle drivers, energy benchmarking and production
qualification remain pending. No host configuration changes were made.

Validation checkpoint: 13 multicore memory/security/VM/VFS/lifecycle
cases passed in each of the ordinary and experimental builds; six
more passed with heap KASAN plus both experimental options. The ordinary
boot/fault suite (12 cases), allocator/IST corruption suite (12 cases),
shell/keyboard/network/USB/graphics checks in BIOS and UEFI, and both
restricted diagnostic boots passed. One UEFI graphics boot timed out
before the kernel banner; the same image passed its isolated retry.
The idle benchmark completed all five paired trials and five additional
firmware/topology checks. No enabled-PCID result is claimed.

## Atomic physical pages, wider isolated scheduling and continuous clock

The ordinary build still uses the existing audited allocator. A separate
`ATOMIC_PAGES=1` configuration replaces its physical-frame allocator with
64-bit CAS free-bit claims and byte-sized ownership state transitions.
All ordinary eligible frames in the existing first-GiB map participate;
there is no permanent reserve. Reuse verifies the free-page poison and
zeroes the page before returning it. Release claims LIVE or SLAB into
RETIRING, poisons and updates heap KASAN before publishing the free bit.
Slab-owned frames cannot be freed through the ordinary interface. Batch
allocations roll back on failure and batch frees reserve all inputs before
publishing any release. General frame operations have no spinlock;
individual calls are not wait-free and slab object management remains
locked. Availability counters are exact at quiescent checkpoints but
may reflect in-flight operations while CPUs allocate concurrently.
The audit requires quiescence, as at the existing batch/boot checkpoints.
The allocator does not defend against all stale-pointer/ABA misuse after
legitimate reallocation. The opt-in allocator and reserved MAGAZINE mode
are mutually exclusive. This is not an expansion beyond the 1 GiB
physical aperture or a production-qualified allocator.

`smp scale` executes 16 independent Ring 3 tasks over all available APs
(up to seven), instead of the previous four-task, three-AP demonstration.
Each task has its own process address space and a fixed round-robin CPU
affinity; the test validates the complete CPU mask, at least three timer
preemptions per task, PID-specific x87/SSE/stack state, exits and exact
free-page restoration. Normal managed process/thread APIs retain their
four-slot limits and shared lifecycle synchronization. This is a wider
isolated-workload path, not a general 16-process managed ABI.

`clock` exposes a BSP-only continuous monotonic nanosecond clock when
invariant TSC is advertised. Frequency is calibrated against the existing
~40 ms PIT channel-2 one-shot during timer self-test. Conversion uses
bounded 64-bit arithmetic, monotonic clamping and an explicit unavailable
result if the feature/calibration is absent. It does not rely on IRQ0
scheduler ticks and advances during HLT. The original scheduler deadlines,
network timeouts and user tick ABI are unchanged. No cross-CPU clock
synchronization, suspend/resume correction, general deadline queue or
fully tickless active scheduler is claimed.

`acpi power` also reports the atomic allocator mode and a bounded AML
static subset parser result. The parser understands literal integer,
string, buffer and package objects, Name/Scope/Device/Processor terms,
and skips length-delimited Method bodies without executing them. It
validates lengths, nesting and byte budgets and fails closed on unknown
syntax. It counts literal _CST/_PSS/_CPC package declarations only when
the whole supported term stream parses; it does not resolve names,
evaluate methods, access operation regions or validate power-state
semantics. It is a foundation for AML work, not a complete interpreter.
Existing restricted QEMU shutdown/reset behavior is unchanged. No AMD
CPPC MSR writes, frequency policy or deep idle transitions are performed.

### Build and reproduce

    make BUILD=build/scale iso
    make ATOMIC_PAGES=1 BUILD=build/atomic iso
    make ATOMIC_PAGES=1 KASAN=1 BUILD=build/atomic-kasan iso
    python3 -B scale_smoke.py build/scale/ghost-native.iso
    python3 -B scale_smoke.py build/atomic/ghost-native.iso --atomic
    python3 -B clock_smoke.py build/scale/ghost-native.iso
    mkdir -p build/aml-corpus
    clang -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=fuzzer,address,undefined aml_fuzz.c -o build/aml-fuzz
    build/aml-fuzz -runs=20000 -max_len=4096 build/aml-corpus

On the Ryzen 3 7320U KVM development host, three 16-task BIOS batches
using the atomic variant took about 180 ms with 2 vCPUs, 83 ms with 4,
and 56 ms with 8; peaks were 1, 3 and 7 respectively. These are topology
observations on the same host, not a controlled allocator speedup or
physical multicore scaling measurement. The calibrated invariant-TSC
clock reported about 2.396 GHz in BIOS and UEFI. Over sampled 0.1/0.5/1.5
second idle intervals the guest/host elapsed ratios were 0.9994..0.9997;
explicitly masking invariant TSC produced the unavailable fallback.
The parser's literal, scope, opaque method and truncation assertions
passed and libFuzzer completed 20,000 ASan/UBSan runs.

Hardware constraints: the host still exposes neither PCID nor INVPCID;
actual enabled-PCID execution remains unverified. There is no external
boot medium attached. Linux RAPL energy_uj is not readable as the current
user; the battery was full, AC connected, and battery power_now was zero.
That zero is not system power consumption. No native physical boot,
physical energy measurement, MSR writes, Linux power configuration or
installed-system changes were performed. Full AML, AMD CPPC, deep idle,
active tickless scheduling, larger managed ABI and production readiness
remain pending.

Final validation: five isolated scale topology/firmware cases in each
allocator configuration (three 16-task batches per case), 13 atomic
multicore memory/security/VM/VFS/lifecycle cases, six atomic+KASAN
multicore cases, four exhaustion/fragmentation cases, 12 atomic memory
corruption/IST cases, 12 atomic+KASAN access cases, 12 ordinary boot/fault
cases, four invariant-TSC/fallback cases, and two diagnostic boots
passed. Two UEFI attempts timed out before the kernel banner and their
isolated retries passed. The firmware timeout cause remains unconfirmed.

## Standalone native system disk (experimental)

This checkpoint introduces an independent UEFI/GPT boot disk, not an
Arch package or a Linux-derived GhostKernel image. It uses GRUB in the
EFI System Partition, with embedded copies of the native kernel and the
serial/graphical recovery entries. There is no Linux runtime in the
image. The private GhostFS partition is 2 MiB; the existing 16-node,
16-KiB-per-file snapshot format remains unchanged. The shell is still a
supervisor monitor, not an authenticated production login service.

Build and test on the Linux development machine, as an ordinary user:

    make -j2 BUILD=build/native-system system-image
    python3 -B system_smoke.py build/native-system/ghost-system.raw
    python3 -B native_host_preflight.py

The image builder needs grub-mkstandalone (x86_64-efi modules), grub-file,
mtools and sgdisk. It creates a new 68 MiB regular file using a temporary
regular-file disk and FAT ESP, validates the GPT, publishes without
overwriting an existing path and prints SHA-256. It never opens a host
block device. Use a new SYSTEM_IMAGE path to rebuild; do not overwrite
an existing image that contains user data. The unsigned EFI image is
not Secure Boot-qualified. `system_smoke.py` requires KVM and OVMF,
boots disposable copies without any ISO, host disk or network attached,
and verifies the original image hash. Do not flash it onto the laptop's
internal SSD.

Root selection requires an explicit boot argument containing the image's
unique GPT partition UUID encoded as its 16 on-disk bytes, a matching
private GhostFS type UUID, validated primary and backup GPT tables, one
unambiguous candidate, sufficient partition capacity and valid volume
magic. All read/write LBAs are bounded to that partition. The existing
KVM signature gate and QEMU NVMe PCI binding remain in place. The NVMe
path uses one aligned PRP page per command (up to eight 512-byte LBAs),
with flushes before publishing commits. The previous snapshot is retained;
a corrupt newer snapshot falls back to the older valid generation.
Ambiguous or unrecognized volumes fall back to RAM without a persistent
root. An I/O failure disables further sync attempts for that boot.
`disk` reports the selected backend and writable status; `sync` explicitly
commits. The ordinary live ISO retains its existing VirtIO behavior.
Read-only recovery entries bypass persistent root mounting and disable
sync. They do not provide a universal hardware write blocker for firmware.

### Replacement gates (all mandatory before an internal-disk migration)

1. Native UEFI boot and physical read-only enumeration from separate
   media; confirm display and input, capture diagnostics and verify the
   existing internal disk was unchanged. Secure Boot support is pending.
2. Actual NVMe controller support, bounded DMA and IOMMU policy, robust
   timeout/reset/error handling, power-loss recovery, and validated writes
   on expendable media. The Acer One Z14-55M target has PCI ID 1dee:1202
   (512-byte logical/physical sectors), not the QEMU NVMe ID 1b36:0010.
3. Target AMD xHCI (1022:1503/1504/1505), RTL8821CE Wi-Fi (10ec:c821),
   Radeon 610M (1002:1506), audio, battery/thermal and suspend support.
   Current bindings do not cover these devices; GOP framebuffer is not
   GPU acceleration. Linux inventory is not physical GhostKernel testing.
4. Scalable persistent filesystem, authentication, unprivileged session,
   service manager, reliable native package/update and rollback mechanism,
   signed release artifacts, broader security audit and fault testing.
5. Application availability or an explicit compatibility plan. Hyprland,
   pacman, Linux binaries, existing Luna workflows and the Arch-based
   desktop will not automatically run on the native kernel.
6. Verified data backup, tested recovery boot, separate target media and
   explicit authorization before any install; never replace the working
   Arch-derived OS based only on QEMU success.

Deployment status: experimental, not ready for physical replacement.
The developer host is still running Linux; no installed-system or firmware
settings were changed. The read-only preflight is an inventory and reports
blocked deployment; it does not certify compatibility.

## Hardware compatibility laboratory (experimental)

    make -j2 HW_LAB=1 BUILD=build/hwlab hwlab-iso
    python3 -B hwlab_smoke.py build/hwlab/ghost-hwlab.iso

The lab boot argument disables automatic storage, USB, network and audio
initialization and persistent root mounting. `hw` lists PCI config-space
identity/class/binding information, validated ACPI table counts, firmware
framebuffer dimensions and power capability bits. Ordinary builds cannot
activate lab-only drivers. In the dedicated lab, explicit `hw nvme confirm`
selects the unique QEMU NVMe device under KVM, or the unique target Biwin
1dee:1202 controller on physical hardware. `hw usb confirm` selects QEMU
xHCI under KVM; the physical lab has separate `hw usb1503 confirm`,
`hw usb1504 confirm`, `hw usb1505 confirm` selections for the target AMD
controllers. Only one controller of each kind is attempted per boot.
The lab NVMe path forces read-only I/O, checks the controller's advertised
ready timeout against a bounded calibrated TSC interval, and refuses
physical initialization without that clock. The xHCI path supports up to
32 4 KiB scratchpad buffers, refuses firmware-owned controllers and
sets up DMA only after the ownership checks. Existing USB storage is
read-only. These are experimental controller probes: resets, configuration
register writes and DMA are intrinsic to initialization. No IOMMU
isolation or physical controller qualification is established. Do not
activate them on the only copy of valuable data. The default native
system still uses the existing KVM-specific storage bindings.

The framebuffer aperture accepts physical addresses above 4 GiB within
the advertised CPU address width and rejects pages overlapping firmware
memory-map usable RAM. It remains a software renderer, not an AMD GPU
command processor driver. ACPI reports validated SSDT/ECDT/IVRS/DMAR
counts and FADT hardware-reduced/low-power S0 flags. Battery and thermal
methods are not evaluated; no EC access or native power policy is added.
Realtek RTL8821CE Wi-Fi, Radeon acceleration, multi-controller USB,
USB3/hubs, physical NVMe writes and physical hardware validation remain
pending. The lab image and no-driver core diagnostic are separate.

### Offline image installation, update and rollback

`native_install.py install SOURCE OUTPUT --sha256 HASH` publishes a
verified copy of a regular GhostOS disk image to a new regular file.
`stage SOURCE OUTPUT --sha256 HASH --kernel NEW_ELF --graphics NEW_ELF`
creates a new UEFI image, retains the source root partition UUID and
copies the root partition byte-for-byte. It verifies both GPT copies,
exact layout, root magic and source hash; it does not authenticate a
release signature or validate every file before boot. `rollback SOURCE
OUTPUT --sha256 HASH` restores a verified prior complete image to a new
file. Rollback intentionally restores the prior data snapshot too. No
command overwrites an existing path, accepts a block-device input or
installs a physical disk. The source image must be offline. Keep the
source and candidate separate; do not attach duplicate roots at once.
The VM test checks data persistence on the staged image and full rollback:

    python3 -B install_smoke.py build/compat/ghost-system.raw build/compat/ghost-native.elf build/compat/ghost-graphics.elf

This is a reversible image-level installer foundation, not a physical
installer, live update service, signed package manager or automatic A/B
boot selector. Real hardware remains blocked by lack of separate boot
media and physical qualification. The installed Linux system and its
internal SSD partition layout were not changed.

Validation: BIOS/UEFI hardware-lab probes (2), ordinary NVMe/AHCI read
regressions (2), USB mass-storage/FAT32 regressions (2), framebuffer and
GUI regressions (2), USB HID interaction/ring-wrap/disconnect regressions
(2), and image install/update/rollback (2, including an upgrade from the
previous native build) passed. One UEFI HID attempt timed out before the
kernel banner and passed on isolated retry. The nonzero scratchpad and
above-4-GiB framebuffer paths were not exercised by these VM devices.
Physical PCI-ID-specific probes have not executed on the Acer hardware.

## Experimental NVMe DMA isolation (VT-d laboratory)

This checkpoint is intentionally KVM/QEMU-only. All PCI driver binding
on physical machines is blocked before probe/PCI command-register writes
until a native isolation backend and hardware qualification exist. This
supersedes the earlier physical `hw nvme` / `hw usb150x` probe workflow.
Read-only PCI and ACPI inventory and firmware framebuffer diagnostics
remain available. A read-only disk command does not imply read-only DMA:
controller completions and read payloads write into RAM.

    make -j2 HW_LAB=1 BUILD=build/iommu hwlab-iso
    python3 -B iommu_smoke.py build/iommu/ghost-hwlab.iso

Use a disposable Q35/KVM VM with `-device intel-iommu,intremap=off` and
only emulated devices. Do not attach host PCI devices or host disks. The
normal release does not enable translation. In the lab shell, `iommu`
reports the candidate, setup stage, lock state, active state and number
of mapped pages. `hw nvme-isolated confirm` explicitly selects the
isolated read-only NVMe path. `hw dmafault confirm` is a destructive
controller self-test (not a disk write): it asks the controller to DMA
a sector into an unmapped sentinel page, checks a matching hardware
fault record (requester, address, write-permission reason), verifies
all sentinel bytes and revokes PCI bus mastering. It renders that
controller unavailable until reboot. Do not run it outside the lab.

The DMAR decoder validates checksum, length, address width, a single
segment-zero DRHD and its bounded device scopes. Only an include-all
unit or a matching direct endpoint scope is accepted; reserved memory
regions, additional units, nonzero segments and unsupported structures
are rejected. A supervisor-only MMIO mapping is used. The driver rejects
active translation/queued or interrupt-remapping states, unsupported
address width, and unsupported write-buffer flush requirements. Static
legacy root/context and four-level second-stage tables are installed,
with explicit global context-cache and IOTLB invalidations; noncoherent
page-table walks receive cache-line flushes. Only the selected bus-zero
NVMe requester has a present context. Its two submission queue pages
are device-read-only, two completion pages device-write-only, and one
bounce page read/write. Driver bookkeeping occupies separate pages.
All other pages are unmapped in that domain. No further PCI driver
bindings are allowed once activation starts; translation stays enabled
on a fault. Missing/unsupported DMAR is rejected instead of silently
falling back to an unisolated NVMe read. This is a single-device lab
backend, not general system-wide DMA protection: no hotplug, dynamic
mappings, interrupt remapping, ATS/PASID, firmware takeover, reserved
regions, multiple units, or real device qualification. The existing
unisolated emulated lab path remains available for legacy tests.

The test boots BIOS and UEFI, checks a normal sector CRC, verifies five
mapped pages, blocks subsequent USB binding, verifies the unmapped DMA
write fault and controller shutdown, and checks the disk hash. Both
firmware modes also test rejection without a DMAR. The parser has
synthetic include-all/direct-scope/malformed fixtures and completed
20,000 ASan/UBSan/libFuzzer iterations:

    mkdir -p build/dmar-corpus
    clang -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=fuzzer,address,undefined dmar_fuzz.c -o build/dmar-fuzz
    build/dmar-fuzz -runs=20000 -max_len=4096 build/dmar-corpus

Host inventory: Acer One Z14-55M exposes IVRS, not DMAR, and Linux
reports 19 IOMMU groups. That does not establish native AMD-Vi support.
The Intel IOMMU is emulated even though the KVM host CPU is AMD.
AMD-Vi IVRS parsing/domain tables, physical DMA isolation, physical
NVMe writes, driver qualification and separate-media native boot remain
pending. No installed OS or physical storage/firmware settings changed.

Final regression checkpoint: four VT-d/missing-DMAR cases, two legacy
hardware-lab cases, twelve VirtIO snapshot persistence/recovery cases,
two ordinary NVMe/AHCI inspection cases, and one native image
install/update/rollback case passed. Two preliminary UEFI attempts
(missing DMAR and ordinary NVMe/AHCI inspection) timed out before the
kernel banner and passed on retry; the firmware cause is unconfirmed.

## AMD-Vi isolation laboratory

This checkpoint adds a second, experimental IOMMU backend for QEMU's
AMD IOMMU (`-device amd-iommu,intremap=off,dma-remap=on`). It does not
activate real AMD-Vi hardware or enable physical PCI driver binding.
The reference for the register/table encodings is AMD publication
48882 (AMD I/O Virtualization Technology specification); QEMU's
`hw/i386/amd_iommu.c` and `amd_iommu.h` were checked for emulator behavior.

The bounded IVRS decoder validates ACPI checksum and lengths, accepts a
single segment-zero IOMMU described by IVHD type 0x10 and/or 0x11 with
consistent identity, MMIO base and selected endpoint coverage. It
rejects alias/range entries, IVMD reserved regions, additional units,
nonzero segments, unsupported types and non-bus-zero requesters. Only
explicit direct selects or an all-device entry with zero settings are
accepted. The laboratory additionally requires a bridge-free bus-zero
PCI inventory and QEMU's AMD IOMMU PCI ID/capability and matching MMIO
base. The four-page supervisor-only register aperture includes the
command/event queue registers. Physical firmware will require a more
general IVRS parser and driver, not this restricted decoder.

A two-page device table covers all 256 possible bus-zero requesters.
Unassigned entries are valid with translation invalid (V=1, TV=0),
not V=0 passthrough entries. The selected device uses a three-level
second-stage domain, with per-page DMA permissions; table, queue and
CPU bookkeeping pages are not mapped to the device. The 256-entry
command and event rings are each one page, with separate completion
storage. Initialization invalidates all 256 DTEs, invalidates the
selected domain and waits for an actual completion write and matching
command head/tail; this exercises ring wraparound. No firmware takeover,
interrupt remapping, ATS, hotplug, DMA to arbitrary allocator pages or
multi-device domains are supported. PCI binding remains locked after
activation begins. NVMe and xHCI must be tested on separate boots.

    make -j2 HW_LAB=1 BUILD=build/amdvi hwlab-iso
    python3 -B iommu_smoke.py build/amdvi/ghost-hwlab.iso --amd
    python3 -B hwlab_smoke.py build/amdvi/ghost-hwlab.iso --amd

`hw nvme-isolated confirm` selects VT-d if a supported DMAR is present,
otherwise attempts AMD-Vi. `hw usb-isolated confirm` selects AMD-Vi
only. `iommu` reports backend, mapping and command/event counters.
NVMe retains five DMA pages and is read-only. xHCI separates ring
metadata, device bookkeeping, context pages and bounce/report pages;
the tested four-slot configuration maps 28 pages. Additional scratchpad
pages are bounded (up to 32, untested nonzero configuration). USB storage
remains read-only. Other bindings are rejected. The existing unisolated
emulated device paths are retained for regression tests.

On a DMA-related error the driver stops the device and revokes PCI bus
mastering. The AMD backend sets its DTE to deny and invalidates the
translation/domain with a completion fence; no automatic reattachment.
The fault self-test checks event type/requester, sentinel bytes and
bus-master revocation. QEMU 11.1.4 reported zero in the event address
field in both BIOS and UEFI. The kernel returns -95 rather than claiming
an exact event-address match in that case; the test independently checks
the exact address in QEMU's `amdvi_page_fault` trace. Do not treat this
emulator-assisted result as hardware event logging qualification.

Parser fixtures and fuzz testing:

    mkdir -p build/ivrs-corpus
    clang -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=fuzzer,address,undefined ivrs_fuzz.c -o build/ivrs-fuzz
    build/ivrs-fuzz -runs=20000 -max_len=4096 build/ivrs-corpus

The parser completed 20,000 ASan/UBSan runs, with checksum repair on
fuzz inputs to exercise record parsing. The Acer host's Linux IVRS
inventory is not proof of native compatibility. Multi-unit and alias
handling, real IOMMU capabilities/coherency and fault semantics,
concurrent device domains, USB scratchpad/hub/USB3 qualification,
physical NVMe writes, separate boot media and bare-metal testing remain
mandatory gates. Installed Linux and the internal SSD are untouched.

Validation checkpoint: AMD-Vi NVMe DMA/fallback (four BIOS/UEFI cases),
AMD-Vi USB storage and enumeration (two), AMD-Vi HID input, ring wrap,
GUI click/drag, detach and PS/2 fallback (two), legacy VT-d DMA/fallback
(four), ordinary NVMe/AHCI inspection (two), and ordinary USB HID (two)
passed. Both the lab and ordinary builds succeeded. The event-address
limitation above was observed in both AMD-Vi NVMe fault cases; no exact
physical-event or USB DMA-fault-injection result is claimed.

## Concurrent AMD-Vi device isolation

This supersedes the separate-boot AMD-Vi restriction above. A single
validated, bridge-free, segment-zero QEMU IOMMU can now host independent
NVMe (domain 1) and xHCI (domain 2) translation tables concurrently.
The second isolated driver may attach only to the same validated unit;
its DMA pages must be disjoint from the other domain's pages. Unisolated
bindings, other drivers and physical hardware activation remain blocked.
The two domain tables and all IOMMU command/event bookkeeping are kept
outside device mappings. A shared event ring is drained and attributed
by requester ID. A fault in one domain does not invalidate the other's
DTE. Malformed events, unknown requesters, overflow and failed fences
instead enter global failure mode, revoke bus mastering on both known
requesters and prohibit further attachment. Global failure injection is
not yet tested. This is a serialized BSP-only laboratory, not an SMP
IOMMU mapping service or a general multi-controller driver.

Runtime mapping changes are restricted to one previously authorized
page per domain. Suspend clears the PTE and fences DTE/IOTLB invalidation;
resume restores only that same page and permissions, with another fence.
Callers must quiesce their device first. No arbitrary allocator-backed
DMA, IOVA allocator, live remapping of in-flight requests, or device
reattachment is implemented.

    make -j2 HW_LAB=1 BUILD=build/multi hwlab-iso
    python3 -B multi_dma_smoke.py build/multi/ghost-hwlab.iso

Manual lab commands: `hw nvme-isolated confirm`, `hw usb-isolated confirm`
(in either order), `iommu`, and `hw dmamap confirm` (quiescent NVMe bounce
page unmap/remap and sector read). `hw dmafault confirm` and `hw usbfault
confirm` deliberately quarantine the corresponding emulated controller
until reboot. The USB test halts xHCI, snapshots its event page, revokes
the page mapping, restarts xHCI, and submits a no-op command that would
write a completion event. It checks that the page is unchanged, the
controller has stopped and bus mastering is revoked. A separate NVMe
read or FAT32 read then demonstrates survival of the nonfaulting domain.
QEMU's zero-address event limitation persists: the kernel returns -95
when exact address verification is unavailable; the host test independently
matches the faulting page in the QEMU trace. Neither test is a physical
hardware qualification or an automatic recovery/restart mechanism.

The read-only ACPI inventory now structurally parses bounded IVHD 0x10
and 0x11 descriptor sets (up to 16 distinct units), direct/extended
selects, ordinary/extended ranges, alias selects/ranges, special records
and IVMD records of the supported fixed size. It checks lengths, range
pairing/order and unit identity consistency and reports counts. Counts
are descriptor-level, so duplicate IVHD formats may describe the same
routes. It does not resolve aliases, validate overlapping routing policies,
interpret all settings or support IVHD 0x40/HID records. The strict
single-unit activation parser remains unchanged. Synthetic multi-unit,
alias-range and malformed-range fixtures and 20,000 ASan/UBSan fuzz runs
passed. Actual host IVRS contents were not read because the Linux sysfs
table is root-only. Read-only PCI inventory confirms that the target
Acer has IOMMU 1022:14b6 and NVMe/USB requesters on nonzero buses.
Multiple active IOMMUs, full requester routing and alias resolution,
interrupt remapping, physical DMA coherency and event qualification,
physical NVMe writes and separate-media acceptance testing remain open.
No external drive is attached; installed Arch and its SSD remain intact.

Final hardened-build validation: both BIOS combined tests passed; an
initial UEFI boot timed out before the kernel banner. Both UEFI cases
then passed on an isolated retry with fresh disposable media. Earlier
single-domain regression cases passed (4 VT-d, 4 AMD-Vi, 2 USB).

## Allocator-backed AMD-Vi DMA buffers and bounded controller recovery

The experimental AMD-Vi laboratory now has a separate 16-slot IOVA
window per domain, backed by ordinary physical allocator frames. A
`dma_buffer` handle carries its CPU address, IOVA and unique allocation
token. Allocation installs the requested device permissions, fences
translation invalidation and publishes the handle only on success.
Release checks domain ownership, slot, frame and token, clears the PTE,
fences invalidation and only then returns the frame to the allocator.
On an uncertain fence, the frame stays pinned and DMA is globally
blocked. The caller must finish all DMA before freeing; no scatter/gather,
SMP mapping concurrency or automatic reclaim of quarantined buffers is
implemented. This API is limited to 16 single-page allocations per
active AMD-Vi domain; the ordinary driver buffers remain static.

`hw dmaalloc confirm` exercises 16 actual NVMe reads through the dynamic
IOVA window, zero-filled frames, bounded exhaustion, forged/stale handles,
reuse with a different token and exact frame accounting. USB remains
operational in the combined tests; dynamic USB transfers are not tested.

`hw nvmerecover confirm` exercises a deliberate quiescent controller stop
and the automatic read-path recovery. It permits one restart per boot
only for the already stopped, read-only AMD-Vi lab controller with an
unfaulted domain, no suspended mappings or allocated dynamic buffers,
and unchanged namespace capacity. The queues are rebuilt and data is
verified by reading a sector before and after restart. A DMA fault,
unknown controller state, or failed restart still quarantines the device;
no automatic reattachment after a security fault is allowed. This is not
arbitrary timeout recovery or physical-device qualification.

`acpi route DECIMAL_REQUESTER_ID` reports a diagnostic IVRS route in PCI
segment zero. The conservative lookup handles ordinary select/range and
alias select/range entries across the parsed units, uses explicit routes
in preference to default entries, follows bounded same-unit alias chains
and rejects ambiguous matches, cycles, missing targets, unsupported
settings and IVMD. It is not a full firmware routing policy, and does
not change the strict single-unit activation gate. The target's physical
IVRS table is root-only and was not read. Multiple active units, full
alias semantics, interrupt remapping, hardware DMA coherency, physical
NVMe writes and bare-metal validation remain pending. No physical drive
or installed operating system was modified.

    make -j2 HW_LAB=1 BUILD=build/dma hwlab-iso
    python3 -B multi_dma_smoke.py build/dma/ghost-hwlab.iso

Final combined tests passed both initialization orders in BIOS and UEFI,
including allocation/exhaustion/release, recovery, alias lookup and
independent fault containment. An earlier UEFI fault assertion failed;
an isolated rerun passed and all four final combined cases passed.
The extended IVRS parser/resolver completed 20,000 ASan/UBSan fuzz runs.
The ordinary system image was built and its install/upgrade/rollback
smoke test passed, preserving the source disk and root contents.

The final single-device regression suite also passed all four VT-d and
four AMD-Vi isolation/fallback cases; one UEFI missing-IOMMU boot timed
out before the kernel banner and passed on retry.

## Physical core acceptance and IVRS qualification (Acer Ryzen 3 7320U)

The operator reported the bare-metal core diagnostic success marker on
actual hardware after verifying the 33 MiB USB image byte-for-byte.
The previous checkpoint's physical UEFI core boot therefore passed
(operator report, no independently captured serial log). CPU, memory,
paging, timer, scheduler and user isolation checks were exercised;
no native storage or DMA controller was enabled. Linux was subsequently
observed running again with the internal NVMe root mounted normally.

A captured 420-byte, checksum-valid IVRS table exposed one physical
IOMMU with three IVHD formats (0x10/0x11/0x40), fixed ranges, alias ranges,
special records, and four variable-length ACPI HID entries. The read-only
parser now understands the bounded type 0x40 record format and validates
HID entry lengths/UID encoding. Fixed PCI entries must precede variable
HID entries. HID records are inventoried, not used to grant PCI access.
Overlapping/conflicting routes still fail conservatively rather than
silently overriding a route. No IVRS hardware activation gate is relaxed.

Host inspection (ordinary user, input is an already captured table):

    clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined ivrs_inspect.c -o build/ivrs-inspect
    build/ivrs-inspect ~/ghost-ivrs.bin 0x100 0x303 0x304 0x400

Actual captured firmware: all four requested PCI routes resolved to
unit 00:00.2, base 0xfd400000, capability offset 0x40, with unchanged
requester IDs. Linux IOMMU group inventory independently showed the
four target PCI functions in groups 9, 14, 15 and 18. This is Linux
inventory and offline firmware parsing, not physical GhostKernel DMA
activation or proof of safe isolation groups. The captured raw table
and fuzz corpus stay local, outside version control.

The refreshed no-driver core ISO also reports read-only PCI DMA route
diagnostics for discovered NVMe and USB controllers. The AMD unit's
conventional PCI capability chain, class/vendor, capability type and
base address are checked against the firmware route. No BAR sizing,
MMIO access, command-register mutation or IOMMU programming is performed.
A failed or unavailable match is reported, not promoted to hardware
qualification. New tests exercised the format 0x40/HID bounds, the
captured firmware with ASan/UBSan, 30,000 fuzz runs, and the no-driver
BIOS/UEFI diagnostics including emulated AMD-Vi capability matching.
A pre-kernel UEFI timeout in the no-IOMMU guest passed on a fresh retry.
The refreshed image still needs its own physical boot; the original
successful USB image remains unchanged. Multiple active IOMMUs, full
alias group policy, interrupt remapping, coherency and DMA fault
handling on physical hardware, and NVMe/USB activation remain pending.

Combined DMA regression: both BIOS initialization orders and both UEFI
initialization orders passed on the final rebuild. An initial NVMe fault
assertion failed despite the emulator trace and quarantine; the failure
was not reclassified as a pass. Added explicit mismatched-event-address
logging without relaxing fault checks. A later pre-kernel UEFI timeout
passed on a separate retry with new disposable media. Physical DMA
remains disabled.

## Batched scatter/gather DMA and temporary USB transfer buffers

The AMD-Vi emulated-device laboratory supports allocating and releasing
up to eight independently owned DMA pages in one transaction, within the
existing sixteen-slot per-domain IOVA window. Each page has its own DMA
permissions and allocation token. Allocation validates all permissions
and reserves every required slot before allocating frames, then publishes
handles only after a completed translation invalidation. Release validates
every handle (including duplicate slots, stale tokens and ownership)
before clearing any translation. Physical frames are freed only after
a successful invalidation fence. Failed fences pin the affected frames
and disable further DMA through the global failure path. A caller must
quiesce DMA before release; this is not a concurrent/SMP-safe DMA API.

`hw dmascatter confirm` exercises a 24-sector NVMe read via a PRP list
stored in its own device-readable page and three device-writable pages
with deliberately nonadjacent IOVAs. Data is compared with independent
single-sector reads. The test checks invalid allocation, forged, stale
and duplicate release handles and verifies exact physical frame accounting.
`hw usbdma confirm` exercises a USB SCSI read with separately allocated
command, data and status buffers, each mapped with direction-specific
permissions, released after validated completion. Normal static driver
paths remain the default; no USB media writes are performed. Failed
transfers quarantine the controller rather than recycling an uncertain
DMA buffer.

NVMe and xHCI completion handling now checks IOMMU fault state before
accepting completion, including a second NVMe check after acknowledging
the completion. This addresses a possible race found during regression;
failed fault assertions are not reclassified as successful results.
The test retries only pre-kernel firmware boot timeouts, with fresh
emulated disks, not kernel failures. The physical DMA activation gate
remains unchanged. The ordinary native and graphics ISO builds succeed.

Validation of this checkpoint: both BIOS initialization orders and the
UEFI NVMe-first case passed the complete combined test. The UEFI
USB-first case timed out twice before the kernel banner, so that case
remains unverified. Earlier builds also exposed intermittent NVMe fault
assertion failures; the final three completed cases passed after adding
completion-boundary fault checks, but a full regression pass is not
claimed. No physical drive was modified. Keep this checkpoint separate
from main pending the missing UEFI validation.

## Transactional AMD-Vi mapping validation and scatter qualification

The lab validates the entire static DMA page plan before publishing any PTE, rejects duplicate pages, invalid permissions, cross-domain overlap and requesters with bus mastering still enabled. DTE domain metadata is written before its translating entry. Command-ring offsets are range/alignment checked; full rings get bounded backpressure handling; completion tokens cannot wrap and failed initialization fences enter the global DMA failure path. Host ASan/UBSan mapping-plan and ring-bound fixtures pass. The QEMU-only, single-unit, bus-zero policy is unchanged.

All four combined BIOS/UEFI NVMe-first/USB-first tests now pass on build/dma-next/ghost-hwlab.iso, including 12 KiB PRP scatter reads, USB direction-specific DMA, bounded NVMe recovery, independent fault containment, exact frame accounting and unchanged disposable disk hashes. UEFI USB-first timed out once before the kernel and passed on a fresh retry; firmware boot reliability is not solved. Trace-based exact denied-page verification remains required when QEMU event addresses are unavailable. Normal check, native ISO, graphics ISO and bare-metal ISO builds passed. Multiple active controllers, full requester/alias policy, interrupt remapping and physical AMD-Vi/NVMe/USB qualification remain pending. No physical disk write or activation performed.

## Multi-controller topology and IOVA planning checkpoint

The host-only IVRS topology planner catalogs up to 16 controllers, distinguishes 16-bit PCI segments and requester IDs, requires duplicate IVHD formats to agree on coverage and effective requester, and rejects ambiguous controller ownership, unsupported settings, IVMD reservations and alias cycles. It groups only explicitly supplied endpoints by resolved controller and effective requester; this is not a complete isolation-group inventory and does not account for bridge/ACS policy or unenumerated aliases. The existing kernel activation gate remains single-unit, bus-zero, QEMU-only.

The reusable IOVA placement planner supports up to 512 pages of occupancy metadata, deterministic scatter placement, contiguous aligned extents and optional segment boundaries. The existing laboratory DMA allocation path now uses its scatter selection within the original 16-slot window. Larger windows and extent placement are host-fixture-tested only; live general-purpose mapping and SMP-safe synchronization remain unimplemented.

Host ASan/UBSan topology and IOVA fixtures passed, as did two 30,000-iteration IVRS fuzz campaigns (one with a synthetic multi-controller seed). The saved Acer IVRS snapshot resolved four inventoried storage/USB requester IDs to one controller and four distinct effective requester groups. This is offline evidence only; no current physical controller initialization or complete group qualification.

All four combined BIOS/UEFI initialization-order tests passed after the IOVA integration, with one UEFI pre-kernel timeout followed by a successful fresh retry. Normal check, native ISO, graphics ISO and bare-metal ISO builds passed. No full normal runtime matrix, physical DMA activation, interrupt remapping or automatic USB recovery claimed.

## Expanded DMA window and runtime routing diagnostics

Kernel read-only ACPI requester lookup now uses the strict IVRS topology resolver for segment zero. PCI capability identity checks remain read-only and the existing single-unit bus-zero activation gate remains unchanged. This does not enable multi-controller device tables or alias-aware hardware attachment.

The QEMU AMD-Vi laboratory dynamic window now contains 64 pages per domain (256 KiB), using the existing dedicated dynamic leaf. Batch release validation uses occupancy metadata rather than a 32-bit shift mask. The NVMe lab test performs 64 actual sector reads into allocated pages, checks exhaustion, rejects duplicate high-index handles atomically, verifies stale-handle rejection and exact physical-frame accounting. All four combined BIOS/UEFI initialization-order cases passed on the first attempt for this build. The read-only diagnostic image also passed BIOS and UEFI with emulated AMD-Vi capability identity checks. Normal check/native/graphics/bare-metal ISO builds passed.

Read-only current Linux inventory reports ivhd0 and the existing nvme/xhci_hcd drivers on the four previously inventoried PCI endpoints, in groups 9, 14, 15 and 18. This is host Linux evidence, not GhostOS physical isolation or activation. Full independent controller tables, active alias routing, SMP synchronization, interrupt remapping and USB recovery remain outstanding. No physical controller activation, disk writes or firmware changes performed.

## Controller-owned state and aligned IOVA allocation

The AMD-Vi laboratory backend now encapsulates device table, command/event rings, completion word, register mapping, controller identity and queue cursors in an aligned controller object. Command enqueue, completion and invalidation helpers take an explicit controller context. A two-object host fixture verifies independent storage and state ownership. Only one object is instantiated in the live lab; 256-entry device table, bus-zero policy, BSP-only mapping and physical activation restrictions remain unchanged. Full-width device tables and active multi-controller/alias attachment are not implemented.

The dynamic allocator supports contiguous IOVA extents within the existing 64-page per-domain window, with alignment and optional boundary expressed in pages. Physical backing need not be contiguous. The existing batch limit of eight pages, whole-request validation, completed invalidation before publication and pinned-frame failure policy remain in force. The lab regression verifies invalid alignment rejection with unchanged output, aligned four-page contiguous allocation, four actual NVMe reads and exact frame accounting.

Legacy PCI configuration address/data port transactions are protected by an IRQ-preserving atomic spin guard. Host eight-thread fixture completes 160,000 serialized updates. This is not full SMP DMA synchronization: driver enumeration/binding, read-modify-write sequences and mapping/queue lifecycle still require external serialization.

Final laboratory build passed all four BIOS/UEFI initialization orders without retries, read-only AMD-Vi diagnostic boots in BIOS and UEFI, and native/graphics/bare-metal ISO builds. No physical activation, interrupt remapping or USB recovery implementation is claimed.

### Full AMD requester table and command serialization

The lab now pins 512 contiguous pages per initialized device table, with
65,536 entries and a size field of 511. Allocation failure stops setup.
The reservation lasts until reboot, including after a failed activation.
The bootstrap limit stays at 16 MiB. Only bus zero is admitted and seeded
for invalidation. One controller is active in the lab. A controller-local
IRQ-preserving lock covers invalidation through completion. Mapping,
event handling and recovery still require the existing BSP restrictions.

    mkdir -p build
    gcc -I. tests/amd_controller_test.c -o build/table-test && build/table-test
    gcc -I. -O2 -c tests/controller_guard_fixture.c -o build/fixture.o
    rustc --edition=2021 --test tests/controller_guard.rs -C link-arg=build/fixture.o -o build/guard-test
    build/guard-test
    make -j4 HW_LAB=1 BUILD=build/guard hwlab-iso
    python3 -B multi_dma_smoke.py build/guard/ghost-hwlab.iso

The Rust test uses two simulated rings without MMIO. The QEMU test
uses one vCPU and both attachment orders under BIOS and UEFI.
Neither qualifies physical hardware or concurrent kernel DMA.

### IVRS route agreement and domain planning

Before attaching an AMD lab device the kernel requires agreement between
the single-unit filter and strict lookup on MMIO base, controller ID,
capability offset and direct requester identity. Aliases remain excluded
from hardware attachment. The single-controller bus-zero limits still apply.

Build the read-only host tools together in the same directory.

    mkdir -p build
    gcc -O2 -Wall -Wextra -Werror ivrs_plan_inspect.c -o build/ivrs-plan
    rustc --edition=2021 -D warnings ivrs_domains.rs -o build/ivrs-domains
    python3 -B tests/ivrs_domains_test.py build/ivrs-domains
    build/ivrs-domains TABLE 0000:0100=1 0000:0303=2

Replace TABLE with a readable IVRS capture. Segment and requester are hex,
domain is decimal 1 through 65535. The Rust tool consumes the sibling
inspector's text output and emits one binding per segment, controller and
effective requester. Conflicts reject the entire proposal. Only supplied
endpoints are checked. No device tables are written and no physical
isolation or completeness of the supplied inventory is implied.

### Isolated xHCI clean-halt recovery

In the single-vCPU KVM hardware lab, polling can restart a cleanly halted
isolated xHCI controller once per boot. A restart requires a stopped run
bit, enabled PCI memory and bus mastering, and an intact AMD domain with
no suspended pages or dynamic allocations. The driver preserves rings and
slots, waits for running state and verifies a no-op command completion.
A failed restart, repeated halt or DMA fault follows the stop and revoke
path. This does not reset or re-enumerate a wedged controller.

The lab command `hw usbhalt confirm` injects one clean stop and calls
the normal poll path. A second injection is rejected before stopping.
Check `usb` for the restart count. Multi-device tests verify post-resume
storage, independent NVMe access and subsequent fault quarantine. The
isolated HID suite exercises input and disconnect after resume.

    make -j4 HW_LAB=1 BUILD=build/resume hwlab-iso
    python3 -B multi_dma_smoke.py build/resume/ghost-hwlab.iso
    python3 -B -c 'import usb_smoke as u; u.IMAGE=u.ROOT/"build/resume/ghost-hwlab.iso"; u.test("BIOS",True); u.test("UEFI",True)'
    python3 -B usb_smoke.py

### Full-leaf IOVA allocation and atomic frame reservations

Both physical allocators support permanent contiguous controller storage.
The atomic allocator claims an entire run of free bits before publishing
pinned frame states, and rolls back a partial claim on collision. Pinned
frames cannot be returned by the ordinary single-page or batch free path.
The hardware lab boot performs a three-page reservation check and a
quiescent memory audit before enabling any lab device.

Each lab AMD domain now has 512 dynamic IOVA pages (2 MiB), up from 64.
Scatter and contiguous batch APIs still accept at most eight pages per
call. Slot metadata remains separate for each domain. Allocation audits
the slot count and mapped/free metadata before choosing an extent.
The NVMe test retains its handles in static lab-only storage to avoid a
large scheduler stack allocation, fills the entire leaf with verified
sector reads, tests exhaustion and handle reuse, and checks exact frame
accounting on completion.

    mkdir -p build
    gcc -I. -O2 -Wall -Wextra -Werror tests/iova_plan_test.c -o build/iova-plan-c-test
    build/iova-plan-c-test
    gcc -I. -O2 -Wall -Wextra -Werror -c tests/iova_plan_fixture.c -o build/iova-plan-fixture.o
    rustc --edition=2021 -D warnings --test tests/iova_plan.rs -C link-arg=build/iova-plan-fixture.o -o build/iova-plan-rust-test
    build/iova-plan-rust-test
    make -j2 HW_LAB=1 BUILD=build/full-window hwlab-iso
    python3 -B multi_dma_smoke.py build/full-window/ghost-hwlab.iso
    make -j2 HW_LAB=1 ATOMIC_PAGES=1 BUILD=build/atomic-window hwlab-iso
    python3 -B multi_dma_smoke.py build/atomic-window/ghost-hwlab.iso

The Rust reference model compares the C planner over exact boundary
fixtures and 4,096 reproducible fragmented cases, including untouched
output on failure. Both emulated allocator configurations use one vCPU,
disposable media presented read-only to the guest and a single active AMD
controller.
Contiguous IOVA space remains limited to one leaf per domain, not a
general address-space allocator. Concurrent DMA transactions, active
multi-controller routing, alias attachment, interrupt remapping and
physical driver activation remain unqualified.

Validation: all four BIOS/UEFI attachment-order cases passed with each
allocator (one atomic UEFI pre-kernel timeout passed on retry). Disk
hashes remained unchanged. The regular native ELF and atomic native ISO
built successfully; the atomic native ISO also passed the two-vCPU BIOS
memory regression. This is not a concurrent DMA test.

### Two-leaf IOVA allocation checkpoint

The AMD-Vi QEMU laboratory now reserves a fixed 1,024-page (4 MiB)
dynamic IOVA window per device domain. Two independently aligned 512-entry
leaf tables are wired into each domain's middle-level table before DTE
publication. Unallocated leaf entries stay zero. The static low-memory
mappings and the new dynamic range remain disjoint, with compile-time
checks on their boundaries and planner capacity. The logical allocator,
token ownership, per-domain occupancy audits, and release validation now
select the appropriate leaf for each page. The existing eight-page batch
limit, bus-mastering restrictions, completion fences, and quarantine
policy are unchanged.

The NVMe lab fills all 1,024 slots with verified reads and then frees
only four adjacent slots (510–513), crossing a 2 MiB page-table boundary.
It verifies that an extent constrained to one 2 MiB boundary fails
without changing caller output or allocating physical frames, while an
unrestricted four-page extent succeeds, returns fresh handles, rejects
stale handles and reads the expected sector through each new mapping.
The remaining exhaustion, duplicate-handle, cleanup and frame-accounting
checks still run. Host C sanitizer fixtures and the independent Rust
planner model also cover exact boundary, oversized, fragmented, and
full-window cases.

Reproduction (unprivileged KVM; disposable emulated disks only):

    mkdir -p build/cross-leaf-tests
    gcc -I. -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined tests/iova_plan_test.c -o build/cross-leaf-tests/iova-plan-c
    build/cross-leaf-tests/iova-plan-c
    gcc -I. -O2 -Wall -Wextra -Werror -c tests/iova_plan_fixture.c -o build/cross-leaf-tests/iova-plan-fixture.o
    rustc --edition=2021 -D warnings --test tests/iova_plan.rs -C link-arg=build/cross-leaf-tests/iova-plan-fixture.o -o build/cross-leaf-tests/iova-plan-rust
    build/cross-leaf-tests/iova-plan-rust
    make -j2 HW_LAB=1 BUILD=build/cross-leaf hwlab-iso
    python3 -B multi_dma_smoke.py build/cross-leaf/ghost-hwlab.iso
    make -j2 HW_LAB=1 ATOMIC_PAGES=1 BUILD=build/cross-leaf-atomic hwlab-iso
    python3 -B multi_dma_smoke.py build/cross-leaf-atomic/ghost-hwlab.iso
    make -j1 BUILD=build/cross-leaf-native check

This remains a bounded, preallocated two-leaf window, not a general
sparse IOVA address-space allocator. Allocation/release remains BSP-only;
multi-controller activation, alias-group attachment, concurrent DMA
transactions, interrupt remapping, and physical hardware qualification
remain pending. No physical storage, USB or IOMMU device is activated by
this change.

Validation: host ASan/UBSan C fixtures and both Rust model tests passed
(including 4,096 reproducible fragmented cases). Both hardware-lab ISOs
built and the regular native kernel check passed. All eight allocator /
BIOS-or-UEFI / attachment-order combinations passed, with unchanged
disposable disk hashes. The regular allocator UEFI run initially timed
out twice before any kernel output; both UEFI orders then passed in a
separate sequential retry. Firmware boot reliability remains an open
issue, not a kernel-runtime failure. All runs used a single vCPU and one
active emulated AMD-Vi controller.

### Allocator-backed sparse DMA leaves

The fixed 4 MiB, 1,024-slot QEMU-only AMD-Vi window now uses allocator-owned
leaf frames instead of permanently embedded 4 KiB tables. At domain
attachment, both dynamic middle-level entries are absent. When a batch
requires an absent leaf, the mapper stages every required table frame and
all payload frames before changing slot metadata or publishing any
hardware links. Allocation failure rolls back unpublished table frames
and leaves handles untouched. Child entries are initialized before parent
links become visible. Per-leaf occupancy, slot tokens, PTE addresses and
middle-table links are audited before normal map and unmap operations.

Release first validates the complete batch, removes its leaf entries,
and removes a middle-table link if the corresponding leaf becomes empty.
Data frames and empty leaf frames return to the allocator only after
completed domain/PDE invalidation. A failed fence retains the uncertain
frames and uses the existing global fail-closed path. Recovery eligibility
requires no live dynamic tables or data mappings.

The lab's full-window test accounts for both payload and table frames,
verifies cross-leaf allocation and fragmentation, and exercises the
independent empty-leaf lifecycle. A low leaf is removed while a high
leaf remains mapped; an NVMe read through the remaining high leaf must
succeed before the low range is reused with a new token. Returning all
handles must restore exact physical frame accounting. Status reports
allocated table pages separately and the combined DMA smoke test asserts
zero retained dynamic leaves at quiescent boundaries for both devices.

Host fixtures exercise a failure at each staged table reservation, a
failed payload batch, untouched results, complete rollback, successful
reservations and escalation of a rollback invariant failure. These use
a simulated allocator, not forced physical OOM in the guest.

    mkdir -p build/sparse-tests
    gcc -I. -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined tests/dma_stage_test.c -o build/sparse-tests/dma-stage
    build/sparse-tests/dma-stage
    make -j2 HW_LAB=1 BUILD=build/sparse-leaf hwlab-iso
    python3 -B multi_dma_smoke.py build/sparse-leaf/ghost-hwlab.iso
    make -j2 HW_LAB=1 ATOMIC_PAGES=1 BUILD=build/sparse-leaf-atomic hwlab-iso
    python3 -B multi_dma_smoke.py build/sparse-leaf-atomic/ghost-hwlab.iso
    make -j1 BUILD=build/sparse-leaf-native check

This is sparse hardware page-table backing within a bounded logical
window, not an arbitrary sparse address-space allocator. Slot metadata
remains dense and mapping/free operations are still serialized on the
BSP. Multi-controller routing, concurrent transactions, alias-group
attachment, interrupt remapping, real-hardware coherency and physical
DMA activation remain unqualified.

Validation: GCC and Clang ASan/UBSan staging fixtures, C IOVA planner
fixtures, and both Rust planner reference tests passed (4,096 fragmented
cases). The normal kernel check and both hardware-lab ISOs built. All
eight BIOS/UEFI and attachment-order combinations passed across the
regular and atomic frame allocators, including actual emulated NVMe
reads, USB transfers, independent fault containment, exact table/data
frame accounting, and unchanged disposable disk hashes. One regular
UEFI run timed out before the kernel and passed on the automatic retry;
firmware boot reliability is still unqualified. All DMA runs were
single-vCPU emulation with one AMD-Vi controller. No physical activation
or installed-system changes were performed.
