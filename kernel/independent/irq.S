.section .text,"ax"
.code64
.extern timer_ticks
.extern timer_idle_active
.extern timer_idle_events
.global timer_irq_entry
timer_irq_entry:
    /* Full asynchronous GPR frame; hardware IRETQ restores RIP/RFLAGS/RSP. */
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    cmpl $0,timer_idle_active(%rip)
    je 8f
    incq timer_idle_events(%rip)
    movb $0x20,%al
    outb %al,$0x20
    jmp 7f
8:  incq timer_ticks(%rip)
    movb $0x20,%al
    outb %al,$0x20
    testb $3,128(%rsp)
    jz 9f
    mov %rsp,%rdi
    and $-16,%rsp
    call user_timer_dispatch
    ud2
9:
    /* RBX is callee-saved, including across a suspended scheduler call. */
    mov %rsp,%rbx
    and $-16,%rsp
    call scheduler_tick
    mov %rbx,%rsp
7:  popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq

/* A spurious IRQ7 has no in-service bit and needs no EOI. */
.global pic_spurious7_entry
pic_spurious7_entry:
    pushq %rax
    movb $0x0b,%al
    outb %al,$0x20
    inb $0x20,%al
    testb $0x80,%al
    jz 1f
    movb $0x20,%al
    outb %al,$0x20
1:  movb $0x0a,%al
    outb %al,$0x20
    popq %rax
    iretq

/* Spurious slave IRQ15 still needs a master cascade EOI. */
.global pic_spurious15_entry
pic_spurious15_entry:
    pushq %rax
    movb $0x0b,%al
    outb %al,$0xa0
    inb $0xa0,%al
    testb $0x80,%al
    jz 2f
    movb $0x20,%al
    outb %al,$0xa0
2:  movb $0x0a,%al
    outb %al,$0xa0
    movb $0x20,%al
    outb %al,$0x20
    popq %rax
    iretq
/* IRQ1: preserve asynchronous context; no scheduler call. */
.global keyboard_irq_entry
keyboard_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call keyboard_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq
.global mouse_irq_entry
mouse_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call mouse_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq
.section .note.GNU-stack,"",@progbits
.section .text,"ax"
.global apic_irq_entry
apic_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call apic_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq
.global apic_spurious_entry
apic_spurious_entry:
    iretq
.global smp_irq_entry
smp_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call smp_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq
.global smp_tlb_irq_entry
smp_tlb_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call smp_tlb_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq

.global smp_sched_irq_entry
smp_sched_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call smp_sched_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq

.global smp_latency_irq_entry
smp_latency_irq_entry:
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    pushq %rbp
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rsp,%rbx
    and $-16,%rsp
    call smp_latency_interrupt
    mov %rbx,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rbp
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax
    iretq
