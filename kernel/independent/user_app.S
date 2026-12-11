.section .text,"ax"
.global _start
_start:
    cmp $0x300,%rdi
    jae .Lvfs
    cmp $0x200,%rdi
    jae .Lipc
    cmp $0x100,%rdi
    jae .Lscheduled
    test %rdi,%rdi
    jz .Lfault
    mov %rdi,%rbx
    mov $3,%eax
    int $0x80
    cmp %rbx,%rax
    jne .Lfail
    cmpq $0x12345678,value(%rip)
    jne .Lfail
    cmpq $0,zeroed(%rip)
    jne .Lfail
    mov %rax,value(%rip)
    movq $0x4748,zeroed(%rip)
    xor %edi,%edi
    jmp .Lexit
.Lfail:
    mov $1,%edi
.Lexit:
    mov $2,%eax
    int $0x80
    ud2
/* Scheduled test modes. No yield or sleep in the two CPU workers.
 * Clock calls only observe time, they do not choose another process. */
.Lscheduled:
    mov %rdi,%r12
    cmp $0x103,%r12
    je .Lfault
    mov $3,%eax
    int $0x80
    mov %rax,%rbx
    cmpq $0x12345678,value(%rip)
    jne .Lfail
    cmpq $0,zeroed(%rip)
    jne .Lfail
    mov %rax,value(%rip)
    cmp $0x102,%r12
    je .Lsleep
    mov $4,%eax
    int $0x80
    lea 8(%rax),%r13
    mov $0x7654321,%r14
    mov $0x1234567,%r15
    mov $0xabc123,%r8
    mov $0xdef456,%r9
.Lbusy:
    pause
    mov $4,%eax
    int $0x80
    cmp %r13,%rax
    jb .Lbusy
    cmp $0x7654321,%r14
    jne .Lfail
    cmp $0x1234567,%r15
    jne .Lfail
    cmp $0xabc123,%r8
    jne .Lfail
    cmp $0xdef456,%r9
    jne .Lfail
    jmp .Lscheduled_done
.Lsleep:
    mov $5,%eax
    xor %edi,%edi
    int $0x80
    cmp $-22,%rax
    jne .Lfail
    mov $4,%eax
    int $0x80
    mov %rax,%r13
    mov $5,%eax
    mov $30,%edi
    int $0x80
    test %rax,%rax
    jne .Lfail
    mov $4,%eax
    int $0x80
    sub %r13,%rax
    cmp $30,%rax
    jb .Lfail
.Lscheduled_done:
    cmp %rbx,value(%rip)
    jne .Lfail
    movq $0x4748,zeroed(%rip)
    xor %edi,%edi
    jmp .Lexit
/* All IPC syscall arguments are scalar. Shared data is at 0x40006000. */
.macro CALL n,arg,expected
    mov $\n,%eax
    mov $\arg,%edi
    int $0x80
    cmp $\expected,%rax
    jne .Lfail
.endm
.Lipc:
    mov $0x40006000,%r15
    cmp $0x200,%rdi
    je .Lproducer
    cmp $0x201,%rdi
    je .Lsemaphore
    cmp $0x202,%rdi
    je .Lconsumer
    cmp $0x203,%rdi
    je .Loutsider
    cmp $0x204,%rdi
    je .Lowner_death
    cmp $0x205,%rdi
    je .Lrecover
    jmp .Lfail
.Lproducer:
    CALL 8,0,0
    CALL 8,0,-35
    incq (%r15)
    CALL 6,11,0
    CALL 6,22,0
    CALL 6,33,0
    CALL 5,8,0
    incq (%r15)
    CALL 9,0,0
    CALL 5,8,0
    CALL 6,44,0
    jmp .Lipc_done
.Lsemaphore:
    CALL 10,0,0
    cmpq $3,(%r15)
    jne .Lfail
    cmpq $0x4748,8(%r15)
    jne .Lfail
    CALL 11,0,0
    CALL 11,0,0
    CALL 11,0,-75
    CALL 10,0,0
    CALL 10,0,0
    jmp .Lipc_done
.Lconsumer:
    CALL 5,8,0
    CALL 7,0,11
    CALL 7,0,22
    CALL 7,0,33
    CALL 9,0,-1
    CALL 8,0,0
    cmpq $2,(%r15)
    jne .Lfail
    incq (%r15)
    CALL 9,0,0
    CALL 7,0,44
    movq $0x4748,8(%r15)
    CALL 11,0,0
    jmp .Lipc_done
.Loutsider:
    CALL 6,77,-13
    CALL 8,0,-13
    mov (%r15),%rax
    jmp .Lfail
.Lowner_death:
    CALL 8,0,0
    movq $0x55,(%r15)
    CALL 5,8,0
    cli
    jmp .Lfail
.Lrecover:
    CALL 5,2,0
    CALL 8,0,-130
    cmpq $0x55,(%r15)
    jne .Lfail
    movq $0x99,(%r15)
    CALL 9,0,0
.Lipc_done:
    xor %edi,%edi
    jmp .Lexit
/* VFS ABI: RAX syscall, RDI arg1, RSI arg2, RDX arg3. */
.macro PATHCALL n,path,flags,expected
    mov $\n,%eax
    lea \path(%rip),%rdi
    mov $\path\()_end-\path,%esi
    mov $\flags,%edx
    int $0x80
    cmp $\expected,%rax
    jne .Lfail
.endm
.macro FDIO n,fd,buf,len,expected
    mov $\n,%eax
    mov $\fd,%edi
    mov \buf,%rsi
    mov $\len,%edx
    int $0x80
    cmp $\expected,%rax
    jne .Lfail
.endm
.macro SEEK fd,offset,expected
    mov $16,%eax
    mov $\fd,%edi
    mov $\offset,%esi
    int $0x80
    cmp $\expected,%rax
    jne .Lfail
.endm
.Lvfs:
    sub $64,%rsp
    mov %rsp,%r14
    cmp $0x300,%rdi
    je .Lvfs_create
    cmp $0x301,%rdi
    je .Lvfs_fault
    cmp $0x302,%rdi
    je .Lvfs_other
    cmp $0x303,%rdi
    je .Lvfs_remove
    jmp .Lfail
.Lvfs_create:
    PATHCALL 17,.Ltmp,0,0
    PATHCALL 17,.Ltmp,0,-17
    PATHCALL 17,.Lsub,0,0
    PATHCALL 17,.Lrelative,0,-22
    PATHCALL 17,.Ldotdot,0,-22
    PATHCALL 17,.Ldouble,0,-22
    PATHCALL 17,.Ltrailing,0,-22
    PATHCALL 17,.Lmissing,0,-2
    PATHCALL 17,.Lroot,0,-17
    PATHCALL 12,.Lnote,7,0
    CALL 20,0,1
    PATHCALL 12,.Lnote,7,-17
    PATHCALL 17,.Lunderfile,0,-20
    lea .Lpayload(%rip),%r15
    FDIO 15,0,%r15,5,5
    SEEK 0,0,0
    mov $0x100000,%r13
    FDIO 14,0,%r13,5,-14
    FDIO 14,0,%r15,5,-14
    mov $0x40002fff,%r13
    FDIO 14,0,%r13,5,-14
    mov $-1,%r13
    FDIO 15,0,%r13,5,-14
    movq $-1,(%r14)
    FDIO 14,0,%r14,5,5
    cmpl $0x736f6867,(%r14)
    jne .Lfail
    cmpb $0x74,4(%r14)
    jne .Lfail
    cmpb $0xff,5(%r14)
    jne .Lfail
    FDIO 14,0,%r14,5,0
    SEEK 0,8,8
    FDIO 15,0,%r15,2,2
    SEEK 0,5,5
    FDIO 14,0,%r14,5,5
    cmpl $0x67000000,(%r14)
    jne .Lfail
    cmpb $0x68,4(%r14)
    jne .Lfail
    SEEK 0,16382,16382
    FDIO 15,0,%r15,3,-27
    SEEK 0,16385,-22
    PATHCALL 19,.Lnote,0,-16
    CALL 13,0,0
    CALL 13,0,-9
    PATHCALL 12,.Lnote,1,0
    FDIO 15,0,%r15,1,-9
    PATHCALL 12,.Lsub,2,-21
    PATHCALL 12,.Lsub,1,1
    CALL 20,1,2
    FDIO 18,1,%r15,32,-14
    FDIO 18,1,%r14,32,1
    cmpb $1,(%r14)
    jne .Lfail
    cmpl $0x65746f6e,1(%r14)
    jne .Lfail
    cmpb $0,5(%r14)
    jne .Lfail
    FDIO 18,1,%r14,32,0
    SEEK 1,0,-29
    FDIO 14,1,%r14,1,-21
    PATHCALL 12,.Lroot,1,2
    FDIO 18,2,%r14,32,1
    cmpb $2,(%r14)
    jne .Lfail
    cmpl $0x00706d74,1(%r14)
    jne .Lfail
    PATHCALL 12,.Lnote,1,3
    PATHCALL 12,.Lnew,7,-24
    PATHCALL 19,.Lnew,0,-2
    PATHCALL 19,.Lsub,0,-16
    PATHCALL 19,.Ltmp,0,-39
    /* Leave descriptors open: exit must release all references. */
    jmp .Lvfs_done
.Lvfs_fault:
    PATHCALL 12,.Lnote,1,0
    FDIO 14,0,%r14,2,2
    CALL 5,10,0
    cli
    jmp .Lfail
.Lvfs_other:
    CALL 5,2,0
    FDIO 14,0,%r14,5,-9
    PATHCALL 12,.Lnote,1,0
    FDIO 14,0,%r14,5,5
    cmpl $0x736f6867,(%r14)
    jne .Lfail
    PATHCALL 19,.Lnote,0,-16
    CALL 13,0,0
    CALL 5,14,0
    jmp .Lvfs_done
.Lvfs_remove:
    PATHCALL 19,.Lroot,0,-16
    PATHCALL 19,.Ltmp,0,-39
    PATHCALL 19,.Lnote,0,0
    PATHCALL 12,.Lnote,1,-2
    PATHCALL 19,.Lsub,0,0
    PATHCALL 19,.Ltmp,0,0
.Lvfs_done:
    xor %edi,%edi
    jmp .Lexit
.Ltmp: .ascii "/tmp"
.Ltmp_end:
.Lsub: .ascii "/tmp/sub"
.Lsub_end:
.Lnote: .ascii "/tmp/sub/note"
.Lnote_end:
.Lnew: .ascii "/tmp/sub/new"
.Lnew_end:
.Lrelative: .ascii "tmp"
.Lrelative_end:
.Ldotdot: .ascii "/tmp/../bad"
.Ldotdot_end:
.Ldouble: .ascii "/tmp//bad"
.Ldouble_end:
.Ltrailing: .ascii "/tmp/"
.Ltrailing_end:
.Lmissing: .ascii "/missing/sub"
.Lmissing_end:
.Lroot: .ascii "/"
.Lroot_end:
.Lunderfile: .ascii "/tmp/sub/note/child"
.Lunderfile_end:
.Lpayload: .ascii "ghost"
.Lfault:
    cli
    jmp .Lfail
.section .data,"aw"
.align 8
value: .quad 0x12345678
.section .bss,"aw",@nobits
.align 8
zeroed: .skip 8
.section .note.GNU-stack,"",@progbits
