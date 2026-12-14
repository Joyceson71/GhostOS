.section .text,"ax"
.code64
.extern exception_panic
.extern breakpoint_count
.global breakpoint_entry
breakpoint_entry:
    incq breakpoint_count(%rip)
    iretq

/* Normalize CPU exception frames: vector, error, interrupted RIP. */
.macro ISR n, err=0
.global isr\n
isr\n:
    .if !\err
    pushq $0
    .endif
    pushq $\n
    jmp fatal_exception
.endm
ISR 0, 0
ISR 1, 0
ISR 2, 0
ISR 4, 0
ISR 5, 0
ISR 6, 0
ISR 7, 0
ISR 8, 1
ISR 9, 0
ISR 10, 1
ISR 11, 1
ISR 12, 1
ISR 13, 1
/* Recoverable Ring 3 page fault: preserve every GPR before C handler.
 * Fatal faults return through the existing normalized exception path. */
.global isr14
isr14:
    pushq $14
    testb $3,24(%rsp)
    jz fatal_exception
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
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
    mov %rsp,%rbx
    lea 120(%rsp),%rdi
    and $-16,%rsp
    call mp_page_fault
    mov %rbx,%rsp
    test %eax,%eax
    jz .Lpf_fatal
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
    add $16,%rsp
    iretq
.Lpf_fatal:
    add $120,%rsp
    jmp fatal_exception
ISR 15, 0
ISR 16, 0
ISR 17, 1
ISR 18, 0
ISR 19, 0
ISR 20, 0
ISR 21, 1
ISR 22, 0
ISR 23, 0
ISR 24, 0
ISR 25, 0
ISR 26, 0
ISR 27, 0
ISR 28, 0
ISR 29, 1
ISR 30, 1
ISR 31, 0
ISR 255
fatal_exception:
    cli
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    /* NMI, machine check and double fault are system faults, not task faults. */
    cmpq $2,(%rsp)
    je 2f
    cmpq $8,(%rsp)
    je 2f
    cmpq $18,(%rsp)
    je 2f
    testb $3,24(%rsp)
    jz 2f
    mov %rsp,%rdi
    and $-16,%rsp
    call user_fault_dispatch
2:  mov 0(%rsp), %rdi
    mov 8(%rsp), %rsi
    mov 16(%rsp), %rdx
    and $-16, %rsp
    call exception_panic
1:  hlt
    jmp 1b
.section .rodata,"a"
.align 8
.global exception_entries
exception_entries:
    .quad isr0
    .quad isr1
    .quad isr2
    .quad breakpoint_entry
    .quad isr4
    .quad isr5
    .quad isr6
    .quad isr7
    .quad isr8
    .quad isr9
    .quad isr10
    .quad isr11
    .quad isr12
    .quad isr13
    .quad isr14
    .quad isr15
    .quad isr16
    .quad isr17
    .quad isr18
    .quad isr19
    .quad isr20
    .quad isr21
    .quad isr22
    .quad isr23
    .quad isr24
    .quad isr25
    .quad isr26
    .quad isr27
    .quad isr28
    .quad isr29
    .quad isr30
    .quad isr31
    .quad isr255
.section .note.GNU-stack,"",@progbits
