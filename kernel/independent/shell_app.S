.section .text,"ax"
.global _start
_start:
    cmp $1,%rdi
    je .Lfault
    cmp $2,%rdi
    je .Lspin
    /* Verify the console syscall rejects supervisor pointers. */
    mov $21,%eax
    mov $0x100000,%edi
    mov $1,%esi
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $21,%eax
    lea message(%rip),%rdi
    mov $message_end-message,%esi
    int $0x80
    cmp $message_end-message,%rax
    jne .Lbad
    xor %edi,%edi
    jmp .Lexit
.Lbad:
    mov $1,%edi
.Lexit:
    mov $2,%eax
    int $0x80
    ud2
.Lfault:
    cli
.Lspin:
    pause
    jmp .Lspin
message: .ascii "Hello from a native GhostOS ELF!\n"
message_end:
.section .data,"aw"
.quad 0x47484f5354
.section .note.GNU-stack,"",@progbits
