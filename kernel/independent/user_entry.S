.section .text,"ax"
.code64
/* Synchronous single-user invocation; only kernel may access this saved stack. */
.global user_enter
user_enter:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    mov %rsp,user_saved_rsp(%rip)
    pushq $0x1b
    pushq %rsi
    pushq $2
    pushq $0x23
    pushq %rdi
    mov %rdx,%rdi
    mov $0x1b,%ax
    mov %ax,%ds
    mov %ax,%es
    xor %eax,%eax
    xor %ebx,%ebx
    xor %ecx,%ecx
    xor %edx,%edx
    xor %esi,%esi
    xor %ebp,%ebp
    xor %r8d,%r8d
    xor %r9d,%r9d
    xor %r10d,%r10d
    xor %r11d,%r11d
    xor %r12d,%r12d
    xor %r13d,%r13d
    xor %r14d,%r14d
    xor %r15d,%r15d
    iretq

.global user_leave
user_leave:
    cli
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
    mov %rdi,%rax
    mov $0x10,%dx
    mov %dx,%ds
    mov %dx,%es
    mov user_saved_rsp(%rip),%rsp
    movq $0,user_saved_rsp(%rip)
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret

/* Resume a complete kernel-owned saved Ring 3 frame. */
.global user_resume
user_resume:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    mov %rsp,user_saved_rsp(%rip)
    mov %rdi,%rsp
    mov $0x1b,%ax
    mov %ax,%ds
    mov %ax,%es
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

.global user_syscall_entry
user_syscall_entry:
    cld
    pushfq
    andq $-262145,(%rsp)
    popfq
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
    mov %rsp,%rdi
    call user_syscall_dispatch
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
.section .bss,"aw",@nobits
.align 8
user_saved_rsp: .skip 8
.section .note.GNU-stack,"",@progbits
