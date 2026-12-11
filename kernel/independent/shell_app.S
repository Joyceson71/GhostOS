.section .text,"ax"
.global _start
_start:
    cmp $6,%rdi
    je .Lstream_fault
    cmp $7,%rdi
    je .Lstream_timeout
    cmp $5,%rdi
    je .Lstream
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
    mov $34,%eax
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
/* Fill every socket slot, then deliberately fault or time out. */
.Lstream_fault:
    mov $1,%r15d
    jmp .Lfill_streams
.Lstream_timeout:
    xor %r15d,%r15d
.Lfill_streams:
    mov $4,%r13d
.Lfill_one:
    mov $34,%eax
    int $0x80
    test %rax,%rax
    jle .Lbad
    dec %r13
    jnz .Lfill_one
    mov $34,%eax
    int $0x80
    cmp $-28,%rax
    jne .Lbad
    test %r15d,%r15d
    jz .Lspin
    cli
    jmp .Lbad
/* Nonblocking TCP client: connect, write, read in pieces, shutdown. */
.Lstream:
    sub $128,%rsp
    mov $30,%eax
    int $0x80
    cmp $-13,%rax
    jne .Lbad
    mov $34,%eax
    int $0x80
    test %rax,%rax
    jle .Lbad
    mov %rax,%r12
    mov $35,%eax
    mov %r12,%rdi
    mov $22,%esi
    int $0x80
    cmp $-13,%rax
    jne .Lbad
    mov $80,%r13d
.Lconnect:
    mov $35,%eax
    mov %r12,%rdi
    mov $8080,%esi
    int $0x80
    test %rax,%rax
    jz .Lstream_connected
    cmp $-11,%rax
    jne .Lbad
    call .Lsleep
    dec %r13
    jnz .Lconnect
    jmp .Lbad
.Lstream_connected:
    mov $36,%eax
    mov %r12,%rdi
    mov $0x100000,%esi
    mov $1,%edx
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $37,%eax
    mov %r12,%rdi
    mov $0x40000000,%esi
    mov $1,%edx
    int $0x80
    cmp $-14,%rax
    jne .Lbad
    mov $36,%eax
    mov %r12,%rdi
    lea stream_msg(%rip),%rsi
    mov $stream_end-stream_msg,%edx
    int $0x80
    cmp $stream_end-stream_msg,%rax
    jne .Lbad
    xor %r14d,%r14d
    mov $100,%r13d
.Lstream_read:
    mov $37,%eax
    mov %r12,%rdi
    lea (%rsp,%r14),%rsi
    mov $3,%edx
    int $0x80
    test %rax,%rax
    jz .Lstream_check
    jg .Lstream_count
    cmp $-11,%rax
    jne .Lbad
    call .Lsleep
    dec %r13
    jnz .Lstream_read
    jmp .Lbad
.Lstream_count:
    add %rax,%r14
    cmp $stream_end-stream_msg,%r14
    ja .Lbad
    jmp .Lstream_read
.Lstream_check:
    cmp $stream_end-stream_msg,%r14
    jne .Lbad
    lea stream_msg(%rip),%rsi
    mov %rsp,%rdi
    mov %r14,%rcx
    repe cmpsb
    jne .Lbad
    mov $60,%r13d
.Lshutdown:
    mov $38,%eax
    mov %r12,%rdi
    int $0x80
    test %rax,%rax
    jz .Lstream_close
    cmp $-11,%rax
    jne .Lbad
    call .Lsleep
    dec %r13
    jnz .Lshutdown
    jmp .Lbad
.Lstream_close:
    mov $39,%eax
    mov %r12,%rdi
    int $0x80
    test %rax,%rax
    jne .Lbad
    mov $39,%eax
    mov %r12,%rdi
    int $0x80
    cmp $-9,%rax
    jne .Lbad
    mov $34,%eax
    int $0x80
    cmp %r12,%rax
    jle .Lbad
    mov $21,%eax
    lea stream_ok(%rip),%rdi
    mov $stream_ok_end-stream_ok,%esi
    int $0x80
    xor %edi,%edi
    jmp .Lexit
.Lsleep:
    mov $5,%eax
    mov $1,%edi
    int $0x80
    ret
stream_msg: .ascii "ring3-tcp"
stream_end:
stream_ok: .ascii "Ring 3 TCP socket PASS\n"
stream_ok_end:
socket_msg: .ascii "ring3-socket"
socket_end:
socket_ok: .ascii "Ring 3 UDP socket PASS\n"
socket_ok_end:
message: .ascii "Hello from a native GhostOS ELF!\n"
message_end:
.section .data,"aw"
.quad 0x47484f5354
.section .note.GNU-stack,"",@progbits
