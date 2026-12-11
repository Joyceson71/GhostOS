.section .text,"ax"
.global _start
_start:
    cmp $0x100,%rdi
    jae .Lscheduled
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
/* Scheduled test modes. No yield or sleep in the two CPU workers.
 * Clock calls only observe time, they do not choose another process. */
.Lscheduled:
    mov %rdi,%r12
    cmp $0x103,%r12
    je .Lfault
    mov $3,%eax
    int $0x80
    mov %rax,%rbx
    cmpq $0x12345678,value(%rip)
    jne .Lfail
    cmpq $0,zeroed(%rip)
    jne .Lfail
    mov %rax,value(%rip)
    cmp $0x102,%r12
    je .Lsleep
    mov $4,%eax
    int $0x80
    lea 8(%rax),%r13
    mov $0x7654321,%r14
    mov $0x1234567,%r15
    mov $0xabc123,%r8
    mov $0xdef456,%r9
.Lbusy:
    pause
    mov $4,%eax
    int $0x80
    cmp %r13,%rax
    jb .Lbusy
    cmp $0x7654321,%r14
    jne .Lfail
    cmp $0x1234567,%r15
    jne .Lfail
    cmp $0xabc123,%r8
    jne .Lfail
    cmp $0xdef456,%r9
    jne .Lfail
    jmp .Lscheduled_done
.Lsleep:
    mov $5,%eax
    xor %edi,%edi
    int $0x80
    cmp $-22,%rax
    jne .Lfail
    mov $4,%eax
    int $0x80
    mov %rax,%r13
    mov $5,%eax
    mov $30,%edi
    int $0x80
    test %rax,%rax
    jne .Lfail
    mov $4,%eax
    int $0x80
    sub %r13,%rax
    cmp $30,%rax
    jb .Lfail
.Lscheduled_done:
    cmp %rbx,value(%rip)
    jne .Lfail
    movq $0x4748,zeroed(%rip)
    xor %edi,%edi
    jmp .Lexit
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
