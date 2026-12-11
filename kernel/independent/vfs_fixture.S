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
.macro path label
    lea \label(%rip),%rdi
    mov $\label\()end-\label,%esi
.endm
.macro openfile label,flags
    path \label
    mov $\flags,%edx
    sys 12
.endm
.macro closefd fd
    mov $\fd,%edi
    sys 13
    zero
.endm
.macro spawn arg
    path program
    mov $\arg,%edx
    sys 66
    test %rax,%rax
    js bad
.endm
_start:
    cmp $1,%rdi
    je child
    cmp $2,%rdi
    je afterexec
    cmp $3,%rdi
    je namedchild
    cmp $4,%rdi
    je faultchild
    cmp $5,%rdi
    je contend
    cmp $6,%rdi
    je contender
    cmp $7,%rdi
    je credparent
    cmp $8,%rdi
    je credchild
    cmp $42,%rdi
    jne bad
    sys 70
    cmp $1000,%rax
    jne bad
    mov $0,%edi
    sys 71
    cmp $-1,%rax
    jne bad
    openfile system,2
    cmp $-13,%rax
    jne bad
    openfile file,7
    zero
    xor %edi,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    sys 68
    movabs $0x200000001,%rcx
    cmp %rcx,%rax
    jne bad
    mov $1,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 14
    cmp $-11,%rax
    jne bad
    # Wrong direction and invalid user pointers.
    mov $1,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $-9,%rax
    jne bad
    mov $2,%edi
    mov $0xc0800000,%esi
    mov $1,%edx
    sys 15
    cmp $-14,%rax
    jne bad
    spawn 1
    mov %rax,%r12
    closefd 2
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    cmp $23,%eax
    jne bad
    mov $1,%edi
    lea buf(%rip),%rsi
    mov $4,%edx
    sys 14
    cmp $4,%rax
    jne bad
    cmpl $0x45504950,buf(%rip)
    jne bad
    mov $1,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 14
    zero
    closefd 1
    # Shared inherited offset: parent A followed by child's B and exec C.
    xor %edi,%edi
    xor %esi,%esi
    sys 16
    zero
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $3,%edx
    sys 14
    cmp $3,%rax
    jne bad
    cmpw $0x4241,buf(%rip)
    jne bad
    cmpb $67,buf+2(%rip)
    jne bad
    closefd 0
    path file
    sys 19
    zero
    # Named FIFO lookup, owner-only open, unlink while open.
    path fifo
    sys 69
    zero
    path fifo
    sys 69
    cmp $-17,%rax
    jne bad
    openfile fifo,1
    zero
    spawn 3
    mov %rax,%r12
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    test %eax,%eax
    jne bad
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 14
    cmp $1,%rax
    jne bad
    cmpb $78,buf(%rip)
    jne bad
    path fifo
    sys 19
    zero
    openfile fifo,1
    cmp $-2,%rax
    jne bad
    closefd 0
    # Capacity, atomic writes, EOF and broken pipe.
    sys 68
    movabs $0x100000000,%rcx
    cmp %rcx,%rax
    jne bad
    mov $1,%edi
    lea buf(%rip),%rsi
    mov $256,%edx
    sys 15
    cmp $256,%rax
    jne bad
    mov $1,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $-11,%rax
    jne bad
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $256,%edx
    sys 14
    cmp $256,%rax
    jne bad
    closefd 0
    mov $1,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $-32,%rax
    jne bad
    closefd 1
    # Faulted child must close inherited writer.
    sys 68
    spawn 4
    mov %rax,%r12
    closefd 1
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    cmp $142,%eax
    jne bad
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 14
    zero
    closefd 0
    path missing
    xor %edx,%edx
    sys 66
    cmp $-2,%rax
    jne bad
    path system
    xor %edx,%edx
    sys 67
    cmp $-8,%rax
    jne bad
    mov $0xc0800000,%edi
    mov $4,%esi
    xor %edx,%edx
    sys 66
    cmp $-14,%rax
    jne bad
    lea msg(%rip),%rdi
    mov $msgend-msg,%esi
    sys 21
    cmp $msgend-msg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
child:
    closefd 1
    mov $1001,%edi
    sys 71
    zero
    mov $1000,%edi
    sys 71
    cmp $-1,%rax
    jne bad
    openfile file,1
    cmp $-13,%rax
    jne bad
    # Existing inherited descriptor remains a capability after uid drop.
    xor %edi,%edi
    lea bb(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    path program
    mov $2,%edx
    sys 67
    jmp bad
afterexec:
    sys 70
    cmp $1001,%rax
    jne bad
    xor %edi,%edi
    lea cc(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    mov $2,%edi
    lea pipeword(%rip),%rsi
    mov $4,%edx
    sys 15
    cmp $4,%rax
    jne bad
    mov $23,%edi
    jmp exit
namedchild:
    # Inherits read endpoint, opens writer by name rather than inheritance.
    openfile fifo,2
    cmp $1,%rax
    jne bad
    mov $1,%edi
    lea nn(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    xor %edi,%edi
    jmp exit
contend:
    openfile file,7
    zero
    spawn 6
    mov %rax,%r12
    spawn 6
    mov %rax,%r13
    mov $32,%r15d
parentwrites:
    xor %edi,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    sys 65
    zero
    dec %r15d
    jnz parentwrites
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    test %eax,%eax
    jne bad
    mov %r13,%rdi
    xor %esi,%esi
    sys 61
    test %eax,%eax
    jne bad
    xor %edi,%edi
    xor %esi,%esi
    sys 16
    zero
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $96,%edx
    sys 14
    cmp $96,%rax
    jne bad
    lea buf(%rip),%rbx
    xor %ecx,%ecx
    xor %edx,%edx
    xor %esi,%esi
countbytes:
    movzbl (%rbx,%rcx),%eax
    cmp $65,%eax
    jne countb
    inc %edx
    jmp nextbyte
countb:
    cmp $66,%eax
    jne bad
    inc %esi
nextbyte:
    inc %ecx
    cmp $96,%ecx
    jb countbytes
    cmp $32,%edx
    jne bad
    cmp $64,%esi
    jne bad
    closefd 0
    path file
    sys 19
    zero
    lea contentionmsg(%rip),%rdi
    mov $contentionend-contentionmsg,%esi
    sys 21
    cmp $contentionend-contentionmsg,%rax
    jne bad
    xor %edi,%edi
    jmp exit
contender:
    mov $32,%r15d
childwrites:
    xor %edi,%edi
    lea bb(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    sys 65
    zero
    dec %r15d
    jnz childwrites
    xor %edi,%edi
    jmp exit
credparent:
    sys 68
    movabs $0x100000000,%rcx
    cmp %rcx,%rax
    jne bad
    spawn 8
    mov %rax,%r12
    closefd 1
credwait:
    xor %edi,%edi
    lea buf(%rip),%rsi
    mov $1,%edx
    sys 14
    cmp $-11,%rax
    jne credready
    sys 65
    jmp credwait
credready:
    cmp $1,%rax
    jne bad
    mov %r12,%rdi
    mov $9,%esi
    sys 62
    cmp $-1,%rax
    jne bad
    closefd 0
    mov %r12,%rdi
    xor %esi,%esi
    sys 61
    test %eax,%eax
    jne bad
    xor %edi,%edi
    jmp exit
credchild:
    closefd 0
    mov $1001,%edi
    sys 71
    zero
    mov $1,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $1,%rax
    jne bad
    # Wait until parent closes read endpoint, then EPIPE proves it
    # completed its signal check while this child remained alive.
credwaitclose:
    mov $1,%edi
    lea aa(%rip),%rsi
    mov $1,%edx
    sys 15
    cmp $-32,%rax
    je credfinished
    sys 65
    jmp credwaitclose
credfinished:
    xor %edi,%edi
    jmp exit
faultchild:
    mov $0xc0800000,%eax
    mov (%rax),%rax
bad:
    mov $1,%edi
exit:
    sys 2
    ud2
program: .ascii "/tmp/mpcheck"
programend:
system: .ascii "/README"
systemend:
missing: .ascii "/tmp/missing"
missingend:
file: .ascii "/tmp/owned"
fileend:
fifo: .ascii "/tmp/channel"
fifoend:
aa: .ascii "A"
bb: .ascii "B"
cc: .ascii "C"
nn: .ascii "N"
pipeword: .ascii "PIPE"
msg: .ascii "VFS inheritance pipes credentials PASS\n"
msgend:
contentionmsg: .ascii "Concurrent inherited file offsets PASS\n"
contentionend:
.section .data,"aw"
buf: .zero 256
.section .note.GNU-stack,"",@progbits
