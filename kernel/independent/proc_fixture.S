.section .text,"ax"
.global _start
.macro sys n
    mov $\n,%eax
    int $0x80
.endm
.macro zero
    test %rax,%rax
    jne bad
.endm
_start:
    mov %rdi,%r13
    and $255,%edi
    cmp $1,%edi
    je child
    cmp $2,%edi
    je signalchild
    cmp $3,%edi
    je execchild
    cmp $4,%edi
    je replaced
    cmp $5,%edi
    je orphanparent
    cmp $6,%edi
    je orphanchild
    cmp $7,%edi
    je grandchild
    cmp $8,%edi
    je faultchild
    cmp $9,%edi
    je spinchild
    cmp $10,%edi
    je rootexec
    cmp $11,%edi
    je killparent
    cmp $12,%edi
    je waitingparent
    cmp $13,%edi
    je waitorphan
    cmp $42,%edi
    jne bad
    sys 3
    mov %rax,%r14
    sys 63
    zero
    movq $0x345678,private(%rip)
    mov $2,%edi
    xor %esi,%esi
    sys 59
    cmp $-2,%rax
    jne bad
    mov $2,%edi
    sys 60
    cmp $-2,%rax
    jne bad
    xor %edi,%edi
    xor %esi,%esi
    sys 61
    cmp $-10,%rax
    jne bad
    # Independent memory and direct parent identity.
    xor %edi,%edi
    mov %r14,%rsi
    shl $8,%rsi
    or $1,%rsi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r12
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    mov %rax,%rdx
    shr $32,%rdx
    cmp %r12,%rdx
    jne bad
    cmp $11,%eax
    jne bad
    cmpq $0x345678,private(%rip)
    jne bad
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    cmp $-10,%rax
    jne bad
    mov %r12,%rdi
    sys 62
    cmp $-3,%rax
    jne bad
    # Exec same image, verify clean data, heap and SSE state; PID retained.
    xor %edi,%edi
    mov $3,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r12
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    mov %rax,%rdx
    shr $32,%rdx
    cmp %r12,%rdx
    jne bad
    cmp $44,%eax
    jne bad
    # Spawn a different catalog image directly.
    mov $1,%edi
    xor %esi,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r12
    xor %edi,%edi
    xor %esi,%esi
    sys 61
    mov %rax,%rdx
    shr $32,%rdx
    cmp %r12,%rdx
    jne bad
    test %eax,%eax
    jne bad
    # Three children hold slots until explicit signals arrive.
    xor %edi,%edi
    mov $2,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r12
    xor %edi,%edi
    mov $2,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r13
    xor %edi,%edi
    mov $2,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r15
    xor %edi,%edi
    mov $2,%esi
    sys 59
    cmp $-11,%rax
    jne bad
    mov %r12,%rdi
    mov $1,%esi
    sys 61
    zero
    mov %r12,%rdi
    xor %esi,%esi
    sys 62
    zero
    mov %r12,%rdi
    mov $99,%esi
    sys 62
    cmp $-22,%rax
    jne bad
    mov %r12,%rdi
    mov $10,%esi
    sys 62
    zero
    mov %r13,%rdi
    mov $15,%esi
    sys 62
    zero
    mov %r15,%rdi
    mov $9,%esi
    sys 62
    zero
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    cmp $17,%eax
    jne bad
    mov %r13,%rdi
    xor %esi,%esi
    sys 61
    cmp $143,%eax
    jne bad
    mov %r15,%rdi
    xor %esi,%esi
    sys 61
    cmp $137,%eax
    jne bad
    xor %edi,%edi
    mov $8,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%rdi
    xor %esi,%esi
    sys 61
    cmp $142,%eax
    jne bad
    xor %edi,%edi
    mov $9,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%rdi
    xor %esi,%esi
    sys 61
    cmp $124,%eax
    jne bad
    xor %edi,%edi
    xor %esi,%esi
    sys 61
    cmp $-10,%rax
    jne bad
    lea msg(%rip),%rdi
    mov $msgend-msg,%esi
    sys 21
    cmp $msgend-msg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
child:
    cmpq $0,private(%rip)
    jne bad
    sys 63
    shr $8,%r13
    cmp %r13,%rax
    jne bad
    mov %rax,%rdi
    mov $9,%esi
    sys 62
    cmp $-3,%rax
    jne bad
    movq $99,private(%rip)
    mov $11,%edi
    jmp exit
signalchild:
    sys 64
    cmp $10,%rax
    jne signalchild
    sys 64
    zero
    mov $17,%edi
    jmp exit
execchild:
    movq $987,private(%rip)
    mov $1,%edi
    sys 41
    cmp $0x40011000,%rax
    jne bad
    movq $12,0x40010000
    mov $123,%eax
    movq %rax,%xmm15
    sys 3
    mov %rax,%rsi
    shl $8,%rsi
    or $4,%rsi
    xor %edi,%edi
    sys 60
    jmp bad
replaced:
    sys 3
    shr $8,%r13
    cmp %r13,%rax
    jne bad
    cmpq $0,private(%rip)
    jne bad
    movq %xmm15,%rax
    zero
    mov $-1,%rdi
    sys 41
    cmp $0x40010000,%rax
    jne bad
    mov $44,%edi
    jmp exit
orphanparent:
    xor %edi,%edi
    mov $6,%esi
    sys 59
    test %rax,%rax
    js bad
    xor %edi,%edi
    jmp exit
orphanchild:
    xor %edi,%edi
    mov $7,%esi
    sys 59
    test %rax,%rax
    js bad
wait_orphan:
    sys 63
    test %rax,%rax
    jne wait_orphan
    xor %edi,%edi
    jmp exit
grandchild:
    sys 63
    test %rax,%rax
    jne grandchild
    lea orphanmsg(%rip),%rdi
    mov $orphanend-orphanmsg,%esi
    sys 21
    cmp $orphanend-orphanmsg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
faultchild:
    mov $0xc0800000,%eax
    mov (%rax),%rax
    jmp bad
spinchild:
    pause
    jmp spinchild
killparent:
    xor %edi,%edi
    mov $12,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%r12
    /* Wait until the child has had several scheduler opportunities.
       Parent may be blocked in waitpid or about to enter it. */
    sys 4
    mov %rax,%r13
1:  sys 4
    sub %r13,%rax
    cmp $3,%rax
    jb 1b
    mov %r12,%rdi
    mov $9,%esi
    sys 62
    zero
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    cmp $137,%eax
    jne bad
    xor %edi,%edi
    jmp exit
waitingparent:
    xor %edi,%edi
    mov $13,%esi
    sys 59
    test %rax,%rax
    js bad
    mov %rax,%rdi
    xor %esi,%esi
    sys 61
    jmp bad
waitorphan:
    sys 63
    test %rax,%rax
    jne waitorphan
    lea killedmsg(%rip),%rdi
    mov $killedend-killedmsg,%esi
    sys 21
    cmp $killedend-killedmsg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
rootexec:
    mov $1,%edi
    xor %esi,%esi
    sys 60
bad:
    mov $1,%edi
exit:
    sys 2
    ud2
msg: .ascii "Process spawn exec wait signal PASS\n"
msgend:
orphanmsg: .ascii "Orphan grandchild reaped PASS\n"
orphanend:
killedmsg: .ascii "Killed parent orphan cleanup PASS\n"
killedend:
.section .data,"aw"
.align 8
private: .quad 0
.section .note.GNU-stack,"",@progbits
