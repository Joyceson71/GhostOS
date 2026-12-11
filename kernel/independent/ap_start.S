/* Relocation-free real-mode trampoline copied to reserved 0x8000. */
.set BASE,0x8000
.section .rodata.ap,"a"
.code16
.global ap_blob_start,ap_blob_end,ap_blob_cr3,ap_blob_stacks,ap_blob_entry
ap_blob_start:
    cli
    cld
    xor %ax,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    lgdt (BASE+ap_gdtr-ap_blob_start)
    mov %cr0,%eax
    or $1,%eax
    mov %eax,%cr0
    ljmpl $0x18,$(BASE+ap_protected-ap_blob_start)
.code32
ap_protected:
    mov $0x10,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    mov %cr4,%eax
    or $0x20,%eax
    mov %eax,%cr4
    mov (BASE+ap_blob_cr3-ap_blob_start),%eax
    mov %eax,%cr3
    mov $0xc0000080,%ecx
    rdmsr
    or $0x900,%eax
    wrmsr
    mov %cr0,%eax
    or $0x80010000,%eax
    mov %eax,%cr0
    ljmpl $0x08,$(BASE+ap_long-ap_blob_start)
.code64
ap_long:
    mov $0x10,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    xor %eax,%eax
    mov %ax,%fs
    mov %ax,%gs
    mov $1,%eax
    cpuid
    shr $24,%ebx
    mov %ebx,%edi
    movabs $(BASE+ap_blob_stacks-ap_blob_start),%rax
    mov (%rax),%rax
    mov (%rax,%rbx,8),%rsp
    test %rsp,%rsp
    jz ap_halt
    xor %ebp,%ebp
    movabs $(BASE+ap_blob_entry-ap_blob_start),%rax
    mov (%rax),%rax
    call *%rax
ap_halt:
    cli
    hlt
    jmp ap_halt
.align 8
ap_gdt:
    .quad 0
    .quad 0x00af9b000000ffff
    .quad 0x00cf93000000ffff
    .quad 0x00cf9b000000ffff
ap_gdtr:
    .word 31
    .long BASE+ap_gdt-ap_blob_start
.align 8
ap_blob_cr3: .quad 0
ap_blob_stacks: .quad 0
ap_blob_entry: .quad 0
ap_blob_end:
.section .note.GNU-stack,"",@progbits
