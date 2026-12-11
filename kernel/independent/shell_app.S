.section .text,"ax"
.global _start
_start:
    cmp $3,%rdi
    je .Lsocket
    cmp $4,%rdi
    je .Ldenied
    cmp $1,%rdi
    je .Lfault
    cmp $2,%rdi
    je .Lspin
    /* Verify the console syscall rejects supervisor pointers. */
    mov $21,%eax
    mov $0x100000,%edi
    mov $1,%esi
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $21,%eax
    lea message(%rip),%rdi
    mov $message_end-message,%esi
    int $0x80
    cmp $message_end-message,%rax
    jne .Lbad
    xor %edi,%edi
    jmp .Lexit
.Lbad:
    mov $1,%edi
.Lexit:
    mov $2,%eax
    int $0x80
    ud2
.Lfault:
    cli
.Lspin:
    pause
    jmp .Lspin
/* Native socket exercise, explicitly granted by the supervisor command. */
.Ldenied:
    mov $30,%eax
    int $0x80
    cmp $-13,%rax
    jne .Lbad
    xor %edi,%edi
    jmp .Lexit
.Lsocket:
    sub $128,%rsp
    mov $30,%eax
    int $0x80
    test %rax,%rax
    jle .Lbad
    mov %rax,%r12
    mov $31,%eax
    mov %r12,%rdi
    mov $0x100000,%esi
    mov $1,%edx
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $32,%eax
    mov %r12,%rdi
    mov $0x40000000,%esi
    mov $1,%edx
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $80,%r13d
.Lsend:
    mov $31,%eax
    mov %r12,%rdi
    lea socket_msg(%rip),%rsi
    mov $socket_end-socket_msg,%edx
    int $0x80
    cmp $socket_end-socket_msg,%rax
    je .Lrecv_start
    cmp $-11,%rax
    jne .Lbad
    mov $5,%eax
    mov $1,%edi
    int $0x80
    dec %r13
    jnz .Lsend
    jmp .Lbad
.Lrecv_start:
    mov $80,%r13d
.Lrecv:
    mov $32,%eax
    mov %r12,%rdi
    mov %rsp,%rsi
    mov $96,%edx
    int $0x80
    cmp $socket_end-socket_msg,%rax
    je .Lcheck
    cmp $-11,%rax
    jne .Lbad
    mov $5,%eax
    mov $1,%edi
    int $0x80
    dec %r13
    jnz .Lrecv
    jmp .Lbad
.Lcheck:
    lea socket_msg(%rip),%rsi
    mov %rsp,%rdi
    mov $socket_end-socket_msg,%ecx
    repe cmpsb
    jne .Lbad
    mov $33,%eax
    mov %r12,%rdi
    int $0x80
    test %rax,%rax
    jne .Lbad
    mov $33,%eax
    mov %r12,%rdi
    int $0x80
    cmp $-9,%rax
    jne .Lbad
    /* Leave a second socket open; exit must reap it. */
    mov $30,%eax
    int $0x80
    cmp %r12,%rax
    jle .Lbad
    mov $21,%eax
    lea socket_ok(%rip),%rdi
    mov $socket_ok_end-socket_ok,%esi
    int $0x80
    xor %edi,%edi
    jmp .Lexit
socket_msg: .ascii "ring3-socket"
socket_end:
socket_ok: .ascii "Ring 3 UDP socket PASS\n"
socket_ok_end:
message: .ascii "Hello from a native GhostOS ELF!\n"
message_end:
.section .data,"aw"
.quad 0x47484f5354
.section .note.GNU-stack,"",@progbits
