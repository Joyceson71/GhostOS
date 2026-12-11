# GhostLibC SDK (v0.0.39)

A small static C runtime for GhostKernel native AP processes. It is
not glibc, musl or a Linux compatibility layer.

## Build a native application

From the independent kernel directory:

    make sdk
    make sdk-examples

The output is in build/sdk: libghostc.a, crt0.o and four native
ELF examples. To build your own program using host GCC/binutils:

    make -C sdk app APP=/absolute/path/main.c OUT=/absolute/path/main.elf

APP and OUT must point to an existing source file and a writable
destination directory, respectively. The SDK compiles one C
translation unit and links it with the startup object and library;
unused functions and data are removed. The SDK Makefile also accepts
CC, LD, AR and BUILD overrides. For multi-file programs compile each
translation unit with the same freestanding flags, then link the
objects, crt0.o and libghostc.a with ../user_app.ld.

Example C source:

    #include <stdio.h>
    #include <stdlib.h>
    int main(int argc, char **argv) {
        const char *mode = getenv("MODE");
        printf("Hello %s (%s)\n", argc > 1 ? argv[1] : "GhostOS",
               mode ? mode : "default");
        return 0;
    }

Transfer the native ELF to the kernel's RAMFS using a supported
removable-media import. In a disposable VM, after mounting its FAT32
media:

    import /HELLO.ELF /tmp/hello
    umount
    smp start
    smp sdk /tmp/hello JD MODE=dev

Do not run the ELF as a Linux executable.

## Public API

- string.h: memcpy, memmove, memset, memcmp, strlen, strnlen,
  strcmp, strncmp, strcpy, strncpy, strchr.
- stdlib.h: malloc, free, calloc, realloc, atoi, getenv, setenv,
  unsetenv, environ, exit, abort.
- stdio.h: stdout, stderr, printf, fprintf, puts, putchar, fputs,
  fputc, fopen, fclose, fflush, fread, fwrite, fseek, feof, ferror.
  Formatting supports %s, %d, %u, %x, %c and %%. No length modifiers,
  widths, precision or floating-point formats. File modes: r, w,
  r+, w+. Only SEEK_SET is supported. stdin is not provided.
- unistd.h: open, close, read, write, lseek, unlink, getpid.
  Native open flags are GHOST_O_RDONLY, GHOST_O_WRONLY,
  GHOST_O_RDWR and GHOST_O_CREAT_EXCL. This is not POSIX open.
- ghost.h: ghost_syscall, ghost_spawn, ghost_exec, ghost_wait,
  ghost_yield, ghost_pipe, ghost_mkfifo, ghost_signal,
  ghost_getuid, ghost_setuid and ghost_argument.
- errno.h: a bounded native errno subset. Wrappers return -1 on
  negative kernel errors and set errno. Raw ghost_syscall
  returns the kernel's negative error unchanged.

The launch packet in ghost_start.h contains argv[0] (absolute path),
up to five more arguments, and up to six NAME=VALUE entries, each
NUL-terminated and at most 63 bytes. Its argument field is the
legacy numeric value. Initialize the entire structure to zero before
filling it, then call ghost_spawn or ghost_exec. Successful exec does
not return. ghost_wait returns the child's PID and stores its exit
status through an optional pointer. Environment mutations via setenv
and unsetenv are local; explicitly copy the desired environment to
a new launch packet.

## Current constraints

- x86-64 static two-segment ELF; code 4 KiB, data/BSS 4 KiB, stack
  4 KiB. Heap reservation up to 128 KiB. Linker rejects oversized
  applications. Keep programs small and select only needed functions.
- Four file descriptors per process; 256-byte I/O transfers and
  256-byte total console output per process. Pipes are nonblocking.
- No host libc or Linux ABI, stdin, floating-point printf,
  general POSIX semantics, native compiler, dynamic linking,
  or thread-safe runtime state.
- The compiler and linker run on the development host. Applications
  execute inside GhostKernel, not under a Linux runtime.
- Test in disposable VMs. Physical hardware is not qualified.

Run the integration suite from the independent kernel directory:

    python3 -B sdk_smoke.py


## Extended and dynamically linked applications

The original app target and user_app.ld retain the legacy one-page
layout. For a larger static native C application, use:

    make -C sdk wide APP=/absolute/path/main.c OUT=/absolute/path/main.elf

The wide target uses wide.ld with up to 32 KiB of RX and 32 KiB
of RW/NX data/BSS. The current RAMFS file-size limit is 16 KiB,
which constrains actual file-backed segments. Stack/heap limits
are unchanged. Use smp sdk for extended GhostLibC programs.

Build the linked examples:

    make sdk-wide

The dynamic example is a fixed-address ET_EXEC image linked against
one ET_DYN shared object. The SDK Makefile demonstrates GCC PIC
compilation, GNU ld SysV hash generation, -z now, SONAME, custom
linker scripts and no host interpreter. The dynamic example uses
raw native syscalls rather than a shared version of GhostLibC.
There is no host runtime dependency.

Import dynamic.elf to /tmp/dynapp and libghost.so to
/tmp/libghost.so using FAT32 media. Then:

    smp start
    smp proc /tmp/dynapp 1

The library snapshot is taken at the start of each process batch.
Its writable pages remain private; revision 2 shares immutable RX pages. Spawn and exec use the same snapshot.
The supported relocation subset and dependency limits are described
in the independent kernel README. This is not general-purpose ELF
dynamic loading, and arbitrary host-built Linux libraries will not
work.

The original ABI revision 1 was defined in ghost_abi.h. The process-mode
ghost_syscall(GHOST_ABI_QUERY,0,0,0) returns GHOST_ABI_REVISION
on this kernel. Legacy syscall numbers and layouts are unchanged.


## Runtime linking (ABI revision 2)

The current loader supports libghost.so and libextra.so, with bounded
recursive dependencies. Library RX pages can share physical backing;
writable data remains private. Library addresses may differ between
processes. Do not rely on the original fixed library RX/RW addresses.
The executable and legacy address layout remain fixed.

    long h = ghost_dlopen("libghost.so");
    void *symbol = h > 0 ? ghost_dlsym((unsigned)h, "chain") : 0;

The wrappers set errno on failure. The library snapshot must already
exist under /tmp at batch startup. Only one dependency graph can be
loaded in an isolated process, with repeated opens of its modules
permitted. No dlclose or arbitrary library paths are supported.
Callers must match the resolved symbol's C type.

    make -C sdk BUILD="$PWD/build/sdk" runtime-link-examples
    python3 -B link_smoke.py

The extra build target produces rtlink.elf, chain.so, libextra.so and
cycle.so (the final file is a negative-test fixture, not an installable
library). See the kernel README for scope and security constraints.


## Position-independent applications (ABI revision 3)

Build a native PIE with a separate PIC GhostLibC archive:

    make -C sdk BUILD="$PWD/build/sdk" pie APP="$PWD/sdk/examples/heap.c" OUT="$PWD/build/sdk/pieheap.elf"

The output uses a bounded relative ET_DYN layout with explicit
entry point and eager relocations. Import it to /tmp/pieheap
and run it with smp sdk /tmp/pieheap heap. The kernel chooses
executable, heap and stack addresses. Existing app/wide targets
retain fixed layouts. The native ABI constants are in ghost_abi.h.

ghost_fork returns a child PID in the parent and zero in the child.
ghost_map_file takes a canonical pathname and returns a private
writable snapshot; ghost_map_shared takes a page count and returns
a shared anonymous mapping inherited through fork. The caller
must track the rounded page count for syscall 43 (unmap).
ghost_mprotect accepts a page-aligned mapping address, count
and GHOST_PROT_NONE, GHOST_PROT_READ or GHOST_PROT_RW.
Errors use errno. No executable permission or file writeback
is available. See the kernel README for the precise limitations.

    python3 -B isolation_smoke.py


## Demand file mappings and named shared memory (ABI revision 4)

ghost_map_file_lazy(path) creates a private in-memory file snapshot
whose pages are mapped only on demand. Reads share immutable cached
backing; writes copy privately. The caller tracks the rounded page
count for syscall 43. No file writeback is provided.

ghost_named_map(name, pages) exclusively creates an object with
1-4 pages; ghost_named_map(name, 0) attaches to an existing object.
Names are at most 31 ASCII alphanumeric, underscore or hyphen
characters. Objects are UID-scoped within a foreground process
batch. ghost_named_unlink removes the name without invalidating
live mappings. The caller must track the object size.

ghost_memory_stat(0) and ghost_memory_stat(1) return free LOW
and NORMAL zone pages; selector 2 returns pressure level 0, 1 or 2.
The library wrappers return errors through errno.

    python3 -B memory_next_smoke.py


## Supervisor protection (ABI revision 5)

GHOST_ABI_CPU_PROTECTION (87) returns enabled SMEP in bit 0,
enabled SMAP in bit 1, and live supervisor AC in bit 2 (expected
clear). Existing user-buffer permissions remain unchanged.
Copies require resident, permitted mappings and reject invalid
ranges before transfer. No automatic COW or demand-fault
resolution is performed for syscall buffers.

    python3 -B security_smoke.py
    python3 -B protection_fault_smoke.py
