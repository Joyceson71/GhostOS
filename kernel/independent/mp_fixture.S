/* Independent ELF fixture linked using the public native user linker script.
 * Argument 42: normal SIMD/x87 test; 1: deliberate supervisor access;
 * 2: infinite loop, verifying FP state until slice-budget termination. */
.section .text,"ax"
.global _start
_start:
    mov %rdi,%r13
    mov $3,%eax
    int $0x80
    mov %rax,%r15
    mov %rax,private(%rip)
    sub $16,%rsp
    movq %xmm0,%rax
    test %rax,%rax
    jne bad
    movq %xmm15,%rax
    test %rax,%rax
    jne bad
    fnstcw (%rsp)
    cmpw $0x37f,(%rsp)
    jne bad
    stmxcsr 4(%rsp)
    cmpl $0x1f80,4(%rsp)
    jne bad
    movq %r15,%xmm0
    mov %r15,%rax
    not %rax
    movq %rax,%xmm15
    fildq private(%rip)
    /* Exercise independent control words, not only register payloads. */
    mov %r15d,%eax
    and $3,%eax
    shl $10,%eax
    or $0x37f,%eax
    mov %ax,cw(%rip)
    fldcw cw(%rip)
    mov %r15d,%eax
    and $3,%eax
    shl $13,%eax
    or $0x1f80,%eax
    mov %eax,mxcsr(%rip)
    ldmxcsr mxcsr(%rip)
    mov $1,%eax
    lea letters(%rip),%rdi
    mov $3,%esi
    int $0x80
    cmp $198,%rax
    jne bad
    mov $1,%eax
    mov $0xc0800000,%edi
    mov $1,%esi
    int $0x80
    cmp $-14,%rax
    jne bad
    mov $30,%eax
    int $0x80
    cmp $-38,%rax
    jne bad
    cmp $1,%r13
    je fault
    cmp $2,%r13
    je spin
    cmp $42,%r13
    jne bad
again:
    call fp_check
    mov $4,%eax
    int $0x80
    cmp $4,%rax
    jb again
    call fp_check
    mov $21,%eax
    lea output(%rip),%rdi
    mov $output_end-output,%esi
    int $0x80
    cmp $output_end-output,%rax
    jne bad
    xor %edi,%edi
    jmp finish
spin:
    call fp_check
    pause
    jmp spin
fault:
    mov $0xc0800000,%eax
    mov (%rax),%rax
bad:
    mov $1,%edi
finish:
    mov $2,%eax
    int $0x80
    ud2
fp_check:
    cmp %r15,private(%rip)
    jne bad
    movq %xmm0,%rax
    cmp %r15,%rax
    jne bad
    movq %xmm15,%rax
    not %rax
    cmp %r15,%rax
    jne bad
    sub $8,%rsp
    fistpq (%rsp)
    cmp %r15,(%rsp)
    jne bad
    fildq (%rsp)
    fnstcw (%rsp)
    movzwl (%rsp),%eax
    cmpw cw(%rip),%ax
    jne bad
    stmxcsr (%rsp)
    mov (%rsp),%eax
    cmp mxcsr(%rip),%eax
    jne bad
    add $8,%rsp
    ret
letters: .ascii "ABC"
output: .ascii "External ELF SSE/x87 PASS\n"
output_end:
.section .data,"aw"
private: .quad 0
mxcsr: .long 0
cw: .word 0
.section .note.GNU-stack,"",@progbits
