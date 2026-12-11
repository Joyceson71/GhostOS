.section .text,"ax"
.global _start
_start:
    test %rdi,%rdi
    jz .Lfault
    mov %rdi,%rbx
    mov $3,%eax
    int $0x80
    cmp %rbx,%rax
    jne .Lfail
    cmpq $0x12345678,value(%rip)
    jne .Lfail
    cmpq $0,zeroed(%rip)
    jne .Lfail
    mov %rax,value(%rip)
    movq $0x4748,zeroed(%rip)
    xor %edi,%edi
    jmp .Lexit
.Lfail:
    mov $1,%edi
.Lexit:
    mov $2,%eax
    int $0x80
    ud2
.Lfault:
    cli
    jmp .Lfail
.section .data,"aw"
.align 8
value: .quad 0x12345678
.section .bss,"aw",@nobits
.align 8
zeroed: .skip 8
.section .note.GNU-stack,"",@progbits
