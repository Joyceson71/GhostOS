.section .text,"ax"
.code64
.extern timer_ticks
.global timer_irq_entry
timer_irq_entry:
    pushq %rax
    incq timer_ticks(%rip)
    movb $0x20,%al
    outb %al,$0x20
    popq %rax
    iretq

/* A spurious IRQ7 has no in-service bit and needs no EOI. */
.global pic_spurious7_entry
pic_spurious7_entry:
    pushq %rax
    movb $0x0b,%al
    outb %al,$0x20
    inb $0x20,%al
    testb $0x80,%al
    jz 1f
    movb $0x20,%al
    outb %al,$0x20
1:  movb $0x0a,%al
    outb %al,$0x20
    popq %rax
    iretq

/* Spurious slave IRQ15 still needs a master cascade EOI. */
.global pic_spurious15_entry
pic_spurious15_entry:
    pushq %rax
    movb $0x0b,%al
    outb %al,$0xa0
    inb $0xa0,%al
    testb $0x80,%al
    jz 2f
    movb $0x20,%al
    outb %al,$0xa0
2:  movb $0x0a,%al
    outb %al,$0xa0
    movb $0x20,%al
    outb %al,$0x20
    popq %rax
    iretq
.section .note.GNU-stack,"",@progbits
