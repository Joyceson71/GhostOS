.section .text,"ax"
.code64
/* Cooperative SysV AMD64 switch: save the callee-saved GPRs and RSP.
 * Caller-saved registers are handled by the C ABI. IF must remain clear. */
.global context_switch
.type context_switch,@function
context_switch:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    movq %rsp,(%rdi)
    movq %rsi,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
.size context_switch,.-context_switch

/* Verify all six callee-saved registers survive a real yield.
 * Save the caller's registers first; align RSP for the nested call. */
.global context_probe
.type context_probe,@function
context_probe:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $8,%rsp
    movq $0x12345,%rbp
    movq $0x23456,%rbx
    movq $0x34567,%r12
    movq $0x45678,%r13
    movq $0x56789,%r14
    movq $0x6789a,%r15
    call thread_yield
    xor %eax,%eax
    cmpq $0x12345,%rbp
    jne 1f
    cmpq $0x23456,%rbx
    jne 1f
    cmpq $0x34567,%r12
    jne 1f
    cmpq $0x45678,%r13
    jne 1f
    cmpq $0x56789,%r14
    jne 1f
    cmpq $0x6789a,%r15
    jne 1f
    mov $1,%eax
1:  addq $8,%rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
.size context_probe,.-context_probe
.section .note.GNU-stack,"",@progbits
