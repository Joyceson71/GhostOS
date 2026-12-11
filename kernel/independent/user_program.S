/* Fixed position-independent Ring 3 test program, copied into an RX page.
 * ABI: int 0x80, RAX number, RDI pointer/status, RSI length, RAX result. */
.section .rodata.user_program,"a"
.code64
.global user_program_start,user_program_end
user_program_start:
    test %rdi,%rdi
    js .Lhigh
    cmp $1,%edi
    je .Lread_kernel
    cmp $2,%edi
    je .Lwrite_code
    cmp $3,%edi
    je .Lnx
    cmp $4,%edi
    je .Lcli
    cmp $5,%edi
    je .Lio
    cmp $6,%edi
    je .Lguard
    cmp $7,%edi
    je .Lirq
    cmp $8,%edi
    je .Lwrite_kernel
    test %edi,%edi
    jne .Lfail
    mov %cs,%ax
    and $3,%eax
    cmp $3,%eax
    jne .Lfail
    mov %ss,%ax
    and $3,%eax
    cmp $3,%eax
    jne .Lfail
    mov $0,%eax
    int $0x80
    cmp $0x4748,%rax
    jne .Lfail
    pushq $0x04030201
    mov %rsp,%rdi
    mov $4,%esi
    mov $1,%eax
    int $0x80
    cmp $10,%rax
    jne .Lfail
    popq %rbx
    cmp $0x04030201,%rbx
    jne .Lfail
    lea .Lbytes(%rip),%rdi
    mov $4,%esi
    mov $1,%eax
    int $0x80
    cmp $10,%rax
    jne .Lfail
    /* Kernel pointer, unmapped hole, end crossing, overflow, too long. */
    mov $0x100000,%edi
    mov $1,%esi
    call .Lbadptr
    mov $0x40001000,%edi
    call .Lbadptr
    mov $0x40000fff,%edi
    mov $2,%esi
    call .Lbadptr
    mov $-1,%rdi
    call .Lbadptr
    mov $0x40002000,%edi
    mov $65,%esi
    call .Lbadptr
    mov $99,%eax
    int $0x80
    cmp $-38,%rax
    jne .Lfail
    xor %edi,%edi
    jmp .Lexit
.Lbadptr:
    mov $1,%eax
    int $0x80
    cmp $-14,%rax
    jne .Lfail
    ret
.Lhigh:
    test $1,%dil
    jnz .Lhigh_write
    mov (%rdi),%al
    jmp .Lfail
.Lhigh_write:
    and $-2,%rdi
    movb $0,(%rdi)
    jmp .Lfail
.Lread_kernel:
    mov $0x100000,%eax
    mov (%rax),%al
    jmp .Lfail
.Lwrite_code:
    mov $0x40000000,%eax
    movb $0,(%rax)
    jmp .Lfail
.Lnx:
    mov $0x40002000,%eax
    movb $0xc3,(%rax)
    call *%rax
    jmp .Lfail
.Lcli:
    cli
    jmp .Lfail
.Lio:
    mov $0x80,%dx
    xor %eax,%eax
    outb %al,%dx
    jmp .Lfail
.Lguard:
    mov $0x40001000,%eax
    mov (%rax),%al
    jmp .Lfail
.Lirq:
    int $0x20
    jmp .Lfail
.Lwrite_kernel:
    /* Supervisor-only writable physical alias, not user code. */
    mov $0x1000000,%eax
    movb $0,(%rax)
.Lfail:
    mov $1,%edi
.Lexit:
    mov $2,%eax
    int $0x80
    ud2
.Lbytes: .byte 1,2,3,4
user_program_end:
.section .note.GNU-stack,"",@progbits
