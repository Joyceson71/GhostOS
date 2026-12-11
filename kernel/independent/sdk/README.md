# GhostLibC SDK (v0.0.34)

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
