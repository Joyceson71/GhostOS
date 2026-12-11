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
    cmp $1,%rdi
    je deadlock
    cmp $2,%rdi
    je orphan
    cmp $3,%rdi
    je ownerexit
    cmp $4,%rdi
    je faultjoin
    cmp $5,%rdi
    je canceljoin
    cmp $6,%rdi
    je yieldlimit
    cmp $42,%rdi
    jne bad
    sys 56
    mov %rax,%r14
    mov %rax,%rdi
    sys 47
    cmp $-35,%rax
    jne bad
    mov $0xc0800000,%edi
    xor %esi,%esi
    sys 46
    cmp $-22,%rax
    jne bad
    mov $0x40004e40,%edi
    sys 54
    cmp $-14,%rax
    jne bad
    mov $0x40004e00,%edi
    sys 54
    zero
    movq $0x12345678,%fs:0
    lea fut(%rip),%rdi
    mov $1,%esi
    sys 48
    cmp $-11,%rax
    jne bad
    lea mutex(%rip),%rdi
    sys 51
    cmp $-1,%rax
    jne bad
    lea mutex(%rip),%rdi
    sys 50
    zero
    lea mutex(%rip),%rdi
    sys 50
    cmp $-35,%rax
    jne bad
    lea worker(%rip),%rdi
    mov $1,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%r12
    lea worker(%rip),%rdi
    mov $2,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%r13
    lea worker(%rip),%rdi
    mov $3,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%r15
    lea worker(%rip),%rdi
    mov $4,%esi
    sys 46
    cmp $-11,%rax
    jne bad
    lea mutex(%rip),%rdi
    sys 51
    zero
wait_arrival:
    mov arrived(%rip),%esi
    cmp $3,%esi
    je ready
    lea arrived(%rip),%rdi
    sys 48
    cmp $-11,%rax
    je wait_arrival
    zero
    jmp wait_arrival
ready:
    lea mutex(%rip),%rdi
    sys 50
    zero
    movl $1,go(%rip)
    lea cond(%rip),%rdi
    mov $4,%esi
    sys 53
    cmp $3,%rax
    jne bad
    lea mutex(%rip),%rdi
    sys 51
    zero
    mov %r12,%rdi
    sys 47
    cmp $11,%rax
    jne bad
    mov %r13,%rdi
    sys 47
    cmp $12,%rax
    jne bad
    mov %r15,%rdi
    sys 47
    cmp $13,%rax
    jne bad
    mov %r12,%rdi
    sys 47
    cmp $-3,%rax
    jne bad
    cmpq $3000,count(%rip)
    jne bad
    # Create again and verify stale handle rejected even with slot reused.
    lea reused(%rip),%rdi
    mov $77,%esi
    sys 46
    test %rax,%rax
    js bad
    cmp %r12,%rax
    je bad
    mov %rax,%r13
    mov %r12,%rdi
    sys 47
    cmp $-3,%rax
    jne bad
    mov %r13,%rdi
    sys 47
    cmp $77,%rax
    jne bad
    cmpq $0x12345678,%fs:0
    jne bad
    sys 55
    cmp $0x40004e00,%rax
    jne bad
    lea msg(%rip),%rdi
    mov $msgend-msg,%esi
    sys 21
    cmp $msgend-msg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
worker:
    mov %rdi,%r12
    mov %rsi,%r13
    # Each worker's TLS base derived from its assigned slot.
    shl $6,%rsi
    lea 0x40004e00(%rsi),%rdi
    sys 54
    zero
    cmpq $0,%fs:0
    jne bad
    mov %r12,%fs:0
    lea mutex(%rip),%rdi
    sys 50
    zero
    lock incl arrived(%rip)
    lea arrived(%rip),%rdi
    mov $4,%esi
    sys 49
checkgo:
    cmpl $0,go(%rip)
    jne work
    lea cond(%rip),%rdi
    lea mutex(%rip),%rsi
    sys 52
    zero
    jmp checkgo
work:
    mov $1000,%ecx
1:  incq count(%rip)
    dec %ecx
    jnz 1b
    lea mutex(%rip),%rdi
    sys 51
    zero
    sys 57
    zero
    cmp %r12,%fs:0
    jne bad
    lea 10(%r12),%rdi
    jmp exit
reused:
    mov %rdi,%r12
    shl $6,%rsi
    lea 0x40004e00(%rsi),%rdi
    sys 54
    zero
    cmpq $0,%fs:0
    jne bad
    mov %r12,%rdi
    jmp exit
deadlock:
    lea fut(%rip),%rdi
    xor %esi,%esi
    sys 48
    jmp bad
orphan:
    lea orphanworker(%rip),%rdi
    xor %esi,%esi
    sys 46
    test %rax,%rax
    js bad
    xor %edi,%edi
    jmp exit
orphanworker:
    lea orphanmsg(%rip),%rdi
    mov $orphanend-orphanmsg,%esi
    sys 21
    cmp $orphanend-orphanmsg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
ownerexit:
    lea abandoned(%rip),%rdi
    xor %esi,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%r12
    mov %r12,%rdi
    sys 47
    cmp $9,%rax
    jne bad
    lea mutex(%rip),%rdi
    sys 50
    zero
    lea mutex(%rip),%rdi
    sys 51
    zero
    xor %edi,%edi
    jmp exit
abandoned:
    lea mutex(%rip),%rdi
    sys 50
    zero
    mov $9,%edi
    jmp exit
faultjoin:
    lea faultworker(%rip),%rdi
    xor %esi,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%rdi
    sys 47
    cmp $142,%rax
    jne bad
    xor %edi,%edi
    jmp exit
canceljoin:
    lea cancelworker(%rip),%rdi
    xor %esi,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%r12
cancelwait:
    mov arrived(%rip),%esi
    cmp $1,%esi
    je cancelnow
    lea arrived(%rip),%rdi
    sys 48
    cmp $-11,%rax
    je cancelwait
    zero
    jmp cancelwait
cancelnow:
    mov %r12,%rdi
    sys 58
    zero
    mov %r12,%rdi
    sys 47
    cmp $125,%rax
    jne bad
    mov %r12,%rdi
    sys 58
    cmp $-3,%rax
    jne bad
    xor %edi,%edi
    jmp exit
cancelworker:
    movl $1,arrived(%rip)
    lea arrived(%rip),%rdi
    mov $4,%esi
    sys 49
    lea fut(%rip),%rdi
    xor %esi,%esi
    sys 48
    jmp bad
yieldlimit:
    lea yielding(%rip),%rdi
    xor %esi,%esi
    sys 46
    test %rax,%rax
    js bad
    mov %rax,%rdi
    sys 47
    cmp $124,%rax
    jne bad
    xor %edi,%edi
    jmp exit
yielding:
    sys 57
    jmp yielding
faultworker:
    mov $0xc0800000,%eax
    mov (%rax),%rax
bad:
    mov $1,%edi
exit:
    sys 2
    ud2
msg: .ascii "Thread lifecycle TLS sync PASS\n"
msgend:
orphanmsg: .ascii "Child survives leader exit PASS\n"
orphanend:
.section .data,"aw"
.align 8
count: .quad 0
mutex: .long 0
cond: .long 0
fut: .long 0
arrived: .long 0
go: .long 0
.section .note.GNU-stack,"",@progbits
