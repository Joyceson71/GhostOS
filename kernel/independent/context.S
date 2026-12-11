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

/* No function calls or yields while sentinels are live. */
.global preempt_probe_a
preempt_probe_a:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    movq $65537,%rax
    movq $65538,%rbx
    movq $65539,%rcx
    movq $65540,%rdx
    movq $65541,%rsi
    movq $65542,%rdi
    movq $65543,%rbp
    movq $65544,%r8
    movq $65545,%r9
    movq $65546,%r10
    movq $65547,%r11
    movq $65548,%r12
    movq $65549,%r13
    movq $65550,%r14
    movq $65551,%r15
    movb $1,preempt_ready+0(%rip)
.Lwait_a:
    pause
    cmpb $1,preempt_gate(%rip)
    jne .Lwait_a
    cmpq $65537,%rax
    jne .Lfail_a
    cmpq $65538,%rbx
    jne .Lfail_a
    cmpq $65539,%rcx
    jne .Lfail_a
    cmpq $65540,%rdx
    jne .Lfail_a
    cmpq $65541,%rsi
    jne .Lfail_a
    cmpq $65542,%rdi
    jne .Lfail_a
    cmpq $65543,%rbp
    jne .Lfail_a
    cmpq $65544,%r8
    jne .Lfail_a
    cmpq $65545,%r9
    jne .Lfail_a
    cmpq $65546,%r10
    jne .Lfail_a
    cmpq $65547,%r11
    jne .Lfail_a
    cmpq $65548,%r12
    jne .Lfail_a
    cmpq $65549,%r13
    jne .Lfail_a
    cmpq $65550,%r14
    jne .Lfail_a
    cmpq $65551,%r15
    jne .Lfail_a
    mov $1,%eax
    jmp .Ldone_a
.Lfail_a:
    xor %eax,%eax
.Ldone_a:
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
.global preempt_probe_b
preempt_probe_b:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    movq $131073,%rax
    movq $131074,%rbx
    movq $131075,%rcx
    movq $131076,%rdx
    movq $131077,%rsi
    movq $131078,%rdi
    movq $131079,%rbp
    movq $131080,%r8
    movq $131081,%r9
    movq $131082,%r10
    movq $131083,%r11
    movq $131084,%r12
    movq $131085,%r13
    movq $131086,%r14
    movq $131087,%r15
    movb $1,preempt_ready+1(%rip)
.Lwait_b:
    pause
    cmpb $1,preempt_gate(%rip)
    jne .Lwait_b
    cmpq $131073,%rax
    jne .Lfail_b
    cmpq $131074,%rbx
    jne .Lfail_b
    cmpq $131075,%rcx
    jne .Lfail_b
    cmpq $131076,%rdx
    jne .Lfail_b
    cmpq $131077,%rsi
    jne .Lfail_b
    cmpq $131078,%rdi
    jne .Lfail_b
    cmpq $131079,%rbp
    jne .Lfail_b
    cmpq $131080,%r8
    jne .Lfail_b
    cmpq $131081,%r9
    jne .Lfail_b
    cmpq $131082,%r10
    jne .Lfail_b
    cmpq $131083,%r11
    jne .Lfail_b
    cmpq $131084,%r12
    jne .Lfail_b
    cmpq $131085,%r13
    jne .Lfail_b
    cmpq $131086,%r14
    jne .Lfail_b
    cmpq $131087,%r15
    jne .Lfail_b
    mov $1,%eax
    jmp .Ldone_b
.Lfail_b:
    xor %eax,%eax
.Ldone_b:
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
.section .note.GNU-stack,"",@progbits
