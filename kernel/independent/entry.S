/* Multiboot2 entry, 32-bit protected mode to x86-64 long mode. */
.section .multiboot,"a"
.align 8
header:
    .long 0xe85250d6, 0, header_end-header
    .long -(0xe85250d6 + (header_end-header))
#ifdef GHOST_GRAPHICS
    .short 5, 1
    .long 20
    .long 800,600,32
    .align 8
#endif
    .short 0, 0
    .long 8
header_end:

.section .text.boot,"ax"
.code32
.global _start
.type _start,@function
_start:
    cli
    cld
    mov %eax, %esi
    mov %ebx, %edi
    mov $stack_top, %esp
    cmp $0x36d76289, %esi
    jne boot_fail

    /* x86-64 target requires extended CPUID long-mode support. */
    mov $0x80000000, %eax
    cpuid
    cmp $0x80000001, %eax
    jb boot_fail
    mov $0x80000001, %eax
    cpuid
    test $(1<<29), %edx
    jz boot_fail

    /* Identity map the first GiB with 512 two-MiB pages. */
    mov $pdpt, %eax
    or $3, %eax
    mov %eax, pml4
    mov $pd, %eax
    or $3, %eax
    mov %eax, pdpt
    xor %ecx, %ecx
1:
    mov %ecx, %eax
    shl $21, %eax
    or $0x83, %eax
    mov %eax, pd(,%ecx,8)
    inc %ecx
    cmp $512, %ecx
    jne 1b
    mov %cr4, %eax
    or $(1<<5), %eax
    mov %eax, %cr4
    mov $pml4, %eax
    mov %eax, %cr3
    mov $0xc0000080, %ecx
    rdmsr
    or $(1<<8), %eax
    wrmsr
    lgdt gdt_ptr
    mov %cr0, %eax
    or $0x80000001, %eax
    mov %eax, %cr0
    ljmp $0x08, $long_entry
boot_fail:
    cli
2:  hlt
    jmp 2b

.code64
long_entry:
    mov $0x10, %ax
    mov %ax, %ds
    mov %ax, %es
    mov %ax, %ss
    xor %eax, %eax
    mov %ax, %fs
    mov %ax, %gs
    mov $stack_top, %rsp
    xor %ebp, %ebp
    /* SysV: magic first, physical Multiboot info address second. */
    mov %esi, %eax
    mov %edi, %esi
    mov %eax, %edi
    call kernel_main
3:  cli
    hlt
    jmp 3b

.section .rodata,"a"
.align 8
gdt:
    .quad 0
    .quad 0x00af9a000000ffff
    .quad 0x00cf92000000ffff
gdt_end:
gdt_ptr:
    .word gdt_end-gdt-1
    .long gdt

.section .bss,"aw",@nobits
.align 4096
pml4: .skip 4096
pdpt: .skip 4096
pd:   .skip 4096
.align 4096
.global boot_stack_guard
boot_stack_guard: .skip 4096
stack_bottom: .skip 16384
stack_top:
.section .note.GNU-stack,"",@progbits
