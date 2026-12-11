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
    mov $__boot_stack_phys_top, %esp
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

    /* A hardware-random 2 MiB slide, or a documented zero-slide fallback.
     * The relocation table is validated at link time by kaslr_reloc.py. */
    mov $1, %eax
    cpuid
    test $(1<<30), %ecx
    jz 4f
    mov $10, %ecx
5:  rdrand %eax
    jc 6f
    loop 5b
    jmp 4f
6:  and $255, %eax
    shl $21, %eax
    mov %eax, boot_slide
    movl $1, boot_entropy
4:  mov boot_slide, %edx
    mov kaslr_table, %ecx
    cmp $8191, %ecx
    ja boot_fail
    test %ecx, %ecx
    jz boot_fail
    mov $kaslr_table+4, %ebx
7:  mov (%ebx), %eax
    btr $31, %eax
    jc 9f
    cmp $0x100000, %eax
    jb boot_fail
    cmp $0xfffffc, %eax
    ja boot_fail
    add %edx, (%eax)
    jmp 10f
9:  cmp $0x100000, %eax
    jb boot_fail
    cmp $0xfffff8, %eax
    ja boot_fail
    add %edx, (%eax)
    adcl $0, 4(%eax)
10: add $4, %ebx
    loop 7b

    /* Identity map the first GiB with 512 two-MiB pages. */
    mov $pdpt, %eax
    or $3, %eax
    mov %eax, pml4
    mov $high_pdpt, %eax
    or $3, %eax
    mov %eax, pml4+4088
    mov $pd, %eax
    or $3, %eax
    mov %eax, pdpt
    mov $high_pd, %eax
    or $3, %eax
    mov %eax, high_pdpt+4080
    mov boot_slide, %edx
    shr $21, %edx
    xor %ecx, %ecx
8:  mov %ecx, %eax
    shl $21, %eax
    or $0x83, %eax
    mov %eax, high_pd(,%edx,8)
    inc %edx
    inc %ecx
    cmp $8, %ecx
    jne 8b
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
    movabs $stack_top, %rsp
    xor %ebp, %ebp
    /* SysV: magic first, physical Multiboot info address second. */
    mov %esi, %eax
    mov %edi, %esi
    mov %eax, %edi
    mov boot_slide(%rip), %edx
    mov boot_entropy(%rip), %ecx
    movabs $kernel_main, %rax
    call *%rax
3:  cli
    hlt
    jmp 3b

.section .rodata.boot,"a"
.align 8
gdt:
    .quad 0
    .quad 0x00af9a000000ffff
    .quad 0x00cf92000000ffff
gdt_end:
gdt_ptr:
    .word gdt_end-gdt-1
    .long gdt

.section .bss.boot,"aw",@nobits
.align 4096
pml4: .skip 4096
pdpt: .skip 4096
pd:   .skip 4096
high_pdpt: .skip 4096
high_pd: .skip 4096
boot_slide: .skip 4
boot_entropy: .skip 4
.section .bss,"aw",@nobits
.align 4096
.global boot_stack_guard
boot_stack_guard: .skip 4096
stack_bottom: .skip 16384
.global stack_top
stack_top:
.section .kaslr,"a"
.align 8
.global kaslr_table
kaslr_table: .skip 32768
.section .note.GNU-stack,"",@progbits
