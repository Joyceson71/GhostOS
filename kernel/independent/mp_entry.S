.section .text,"ax"
.code64
.global mp_resume
mp_resume:
    push %rbp
    push %rbx
    push %r12
    push %r13
    push %r14
    push %r15
    mov %rsp,(%rsi)
    mov %rdi,%rsp
    mov $0x1b,%ax
    mov %ax,%ds
    mov %ax,%es
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rbp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %rcx
    pop %rbx
    pop %rax
    iretq
.global mp_leave
mp_leave:
    cli
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov $0x10,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %rdi,%rsp
    mov %rsi,%rax
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %rbx
    pop %rbp
    ret
.global mp_timer_entry
mp_timer_entry:
    push %rax
    push %rbx
    push %rcx
    push %rdx
    push %rsi
    push %rdi
    push %rbp
    push %r8
    push %r9
    push %r10
    push %r11
    push %r12
    push %r13
    push %r14
    push %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rdi
    mov %rsp,%rbx
    and $-16,%rsp
    call mp_timer
    mov %rbx,%rsp
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rbp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %rcx
    pop %rbx
    pop %rax
    iretq

/* Self-contained Ring 3 program, no external references. 
 * RDI = mode: normal, deliberate fault, or deadline spin. */
.section .rodata.mp,"a"
.global mp_program_start,mp_program_end
mp_program_start:
    mov %rdi,%r13
    mov $0x40004000,%r12
    mov $0x12345678,%r14d
    mov $3,%eax
    int $0x80
    mov %rax,(%r12)
    mov %rax,%r15
    mov $0,%eax
    int $0x80
    cmp $0x4748,%rax
    jne mp_bad
    mov $99,%eax
    int $0x80
    cmp $-38,%rax
    jne mp_bad
    /* Verify freshly initialized state and install PID-specific x87/SSE values. */
    movq %xmm0,%rax
    test %rax,%rax
    jne mp_bad
    movq %xmm15,%rax
    test %rax,%rax
    jne mp_bad
    sub $16,%rsp
    fnstcw (%rsp)
    cmpw $0x37f,(%rsp)
    jne mp_bad
    stmxcsr 4(%rsp)
    cmpl $0x1f80,4(%rsp)
    jne mp_bad
    movq %r15,%xmm0
    mov %r15,%rax
    not %rax
    movq %rax,%xmm15
    fildq (%r12)
    cmp $1,%r13
    je mp_fault_probe
    cmp $2,%r13
    je mp_spin
    /* Check independent data, register/stack preservation, and actual
       timer preemption. Work until at least three preemptions. */
    push %r14
mp_loop:
    call mp_fx_check
    mov $20000,%ecx
1:  dec %ecx
    jnz 1b
    incq 8(%r12)
    mov $4,%eax
    int $0x80
    cmp $3,%rax
    jb mp_loop
    call mp_fx_check
    pop %rax
    cmp %r14,%rax
    jne mp_bad
    cmp %r15,(%r12)
    jne mp_bad
    cmp $0x12345678,%r14
    jne mp_bad
    mov $40,%eax
    int $0x80
    mov %rax,16(%r12)
    xor %edi,%edi
    mov $2,%eax
    int $0x80
mp_fault_probe:
    mov $0xc0800000,%eax
    mov (%rax),%rax
    jmp mp_bad
mp_spin:
    call mp_fx_check
    pause
    jmp mp_spin
mp_fx_check:
    movq %xmm0,%rax
    cmp %r15,%rax
    jne mp_bad
    movq %xmm15,%rax
    not %rax
    cmp %r15,%rax
    jne mp_bad
    sub $8,%rsp
    fistpq (%rsp)
    cmp %r15,(%rsp)
    jne mp_bad
    fildq (%rsp)
    add $8,%rsp
    ret
mp_bad:
    mov $1,%edi
    mov $2,%eax
    int $0x80
    ud2
mp_program_end:
.section .note.GNU-stack,"",@progbits
