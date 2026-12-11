.section .text,"ax"
.global _start
_start:
    cmp $0x200,%rdi
    jae .Lipc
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
/* All IPC syscall arguments are scalar. Shared data is at 0x40006000. */
.macro CALL n,arg,expected
    mov $\n,%eax
    mov $\arg,%edi
    int $0x80
    cmp $\expected,%rax
    jne .Lfail
.endm
.Lipc:
    mov $0x40006000,%r15
    cmp $0x200,%rdi
    je .Lproducer
    cmp $0x201,%rdi
    je .Lsemaphore
    cmp $0x202,%rdi
    je .Lconsumer
    cmp $0x203,%rdi
    je .Loutsider
    cmp $0x204,%rdi
    je .Lowner_death
    cmp $0x205,%rdi
    je .Lrecover
    jmp .Lfail
.Lproducer:
    CALL 8,0,0
    CALL 8,0,-35
    incq (%r15)
    CALL 6,11,0
    CALL 6,22,0
    CALL 6,33,0
    CALL 5,8,0
    incq (%r15)
    CALL 9,0,0
    CALL 5,8,0
    CALL 6,44,0
    jmp .Lipc_done
.Lsemaphore:
    CALL 10,0,0
    cmpq $3,(%r15)
    jne .Lfail
    cmpq $0x4748,8(%r15)
    jne .Lfail
    CALL 11,0,0
    CALL 11,0,0
    CALL 11,0,-75
    CALL 10,0,0
    CALL 10,0,0
    jmp .Lipc_done
.Lconsumer:
    CALL 5,8,0
    CALL 7,0,11
    CALL 7,0,22
    CALL 7,0,33
    CALL 9,0,-1
    CALL 8,0,0
    cmpq $2,(%r15)
    jne .Lfail
    incq (%r15)
    CALL 9,0,0
    CALL 7,0,44
    movq $0x4748,8(%r15)
    CALL 11,0,0
    jmp .Lipc_done
.Loutsider:
    CALL 6,77,-13
    CALL 8,0,-13
    mov (%r15),%rax
    jmp .Lfail
.Lowner_death:
    CALL 8,0,0
    movq $0x55,(%r15)
    CALL 5,8,0
    cli
    jmp .Lfail
.Lrecover:
    CALL 5,2,0
    CALL 8,0,-130
    cmpq $0x55,(%r15)
    jne .Lfail
    movq $0x99,(%r15)
    CALL 9,0,0
.Lipc_done:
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
