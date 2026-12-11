.section .text,"ax"
.global _start
_start:
    mov %rdi,%r13
    mov %rsi,%r12
    cmp $43,%r13
    je threads
    cmp $44,%r13
    je threadguard
    cmp $45,%r13
    je threadspin
    /* Reserve three heap pages without backing them. */
    mov $41,%eax
    mov $3,%edi
    int $0x80
    cmp $0x40013000,%rax
    jne bad
    mov $0x40010000,%r14d
    mov $3,%eax
    int $0x80
    mov %rax,%r15
    /* Read demand fault, then zero-page COW write. */
    cmpq $0,(%r14)
    jne bad
    mov %r15,(%r14)
    /* Write-first demand allocation. */
    mov %r15,4096(%r14)
    cmpq $0,8192(%r14)
    jne bad
    mov $42,%eax
    mov $2,%edi
    mov $3,%esi
    int $0x80
    cmp $0x40030000,%rax
    jne bad
    mov %rax,%rbx
    cmpq $0,(%rbx)
    jne bad
    movq $65,(%rbx)
    movq $66,4096(%rbx)
    /* Resident dynamic mapping accepted by byte-sum syscall. */
    mov $1,%eax
    mov %rbx,%rdi
    mov $1,%esi
    int $0x80
    cmp $65,%rax
    jne bad
    /* Reject invalid parameters, overflow, unmapped pointers. */
    mov $42,%eax
    mov $33,%edi
    mov $3,%esi
    int $0x80
    cmp $-22,%rax
    jne bad
    mov $42,%eax
    mov $1,%edi
    mov $7,%esi
    int $0x80
    cmp $-22,%rax
    jne bad
    mov $43,%eax
    lea 1(%rbx),%rdi
    mov $1,%esi
    int $0x80
    cmp $-22,%rax
    jne bad
    mov $1,%eax
    mov $0x40050000,%edi
    mov $1,%esi
    int $0x80
    cmp $-14,%rax
    jne bad
    /* Preserve mappings and registers across scheduler migration. */
waitslice:
    mov $4,%eax
    int $0x80
    cmp $4,%rax
    jb waitslice
    cmp %r15,(%r14)
    jne bad
    cmp %r15,4096(%r14)
    jne bad
    cmpq $65,(%rbx)
    jne bad
    cmpq $66,4096(%rbx)
    jne bad
    cmp $2,%r13
    je nx
    mov $43,%eax
    mov %rbx,%rdi
    mov $2,%esi
    int $0x80
    test %rax,%rax
    jne bad
    cmp $1,%r13
    je removed
    mov $42,%eax
    mov $2,%edi
    mov $3,%esi
    int $0x80
    cmp %rbx,%rax
    jne bad
    cmpq $0,(%rbx)
    jne bad
    mov $41,%eax
    xor %edi,%edi
    int $0x80
    cmp $0x40010000,%rax
    jne bad
    cmp $3,%r13
    je shrunk
    mov $41,%eax
    mov $1,%edi
    int $0x80
    cmp $0x40011000,%rax
    jne bad
    cmpq $0,(%r14)
    jne bad
    mov $44,%eax
    int $0x80
    cmp $7,%rax
    jne bad
    mov $45,%eax
    int $0x80
    cmp $2,%rax
    jne bad
    mov $21,%eax
    lea vmmsg(%rip),%rdi
    mov $vmend-vmmsg,%esi
    int $0x80
    cmp $vmend-vmmsg,%rax
    jne bad
    xor %edi,%edi
    jmp finish
removed:
    mov (%rbx),%rax
    jmp bad
nx:
    movb $0xc3,(%rbx)
    call *%rbx
    jmp bad
shrunk:
    mov (%r14),%rax
    jmp bad
threadguard:
    mov -4104(%rsp),%rax
    jmp bad
threadspin:
    pause
    jmp threadspin
threads:
    cmp $3,%r12
    ja bad
    mov %rsp,%r14
    /* Separate stack, TLS-like register and floating-point state. */
    mov $3,%eax
    int $0x80
    mov %rax,%r15
    push %r15
    movq %r15,%xmm15
    lea slots(%rip),%rbx
    mov %r14,(%rbx,%r12,8)
    lock incl arrived(%rip)
    /* All contexts participate; bounded scheduler preemption allows
       the final thread to arrive even on a single participating AP. */
threadwait:
    cmpl $4,arrived(%rip)
    jne threadwait
    mov $5000,%ecx
threadloop:
    lock incq counter(%rip)
    dec %ecx
    jnz threadloop
    lock incl finished(%rip)
threadend:
    cmpl $4,finished(%rip)
    jne threadend
    cmpq $20000,counter(%rip)
    jne bad
    movq %xmm15,%rax
    cmp %r15,%rax
    jne bad
    pop %rax
    cmp %r15,%rax
    jne bad
    /* Shared address space allows reads of all thread stack addresses,
       but each thread must have a distinct assigned stack. */
    mov (%rbx,%r12,8),%rax
    cmp %r14,%rax
    jne bad
    xor %ecx,%ecx
checkstacks:
    cmp %r12,%rcx
    je skip
    cmp %r14,(%rbx,%rcx,8)
    je bad
skip:
    inc %ecx
    cmp $4,%ecx
    jb checkstacks
    mov $42,%eax
    mov $1,%edi
    mov $3,%esi
    int $0x80
    cmp $-13,%rax
    jne bad
    mov $21,%eax
    lea threadmsg(%rip),%rdi
    mov $threadmsgend-threadmsg,%esi
    int $0x80
    cmp $threadmsgend-threadmsg,%rax
    jne bad
    xor %edi,%edi
    jmp finish
bad:
    mov $1,%edi
finish:
    mov $2,%eax
    int $0x80
    ud2
vmmsg: .ascii "Dynamic VM and COW PASS\n"
vmend:
threadmsg: .ascii "Shared address space threads PASS\n"
threadmsgend:
.section .data,"aw"
.align 8
counter: .quad 0
slots: .zero 32
arrived: .long 0
finished: .long 0
.section .note.GNU-stack,"",@progbits
