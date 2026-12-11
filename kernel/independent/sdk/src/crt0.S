.section .text.start,"ax"
.global _start
_start:
    xor %ebp,%ebp
    cld
    and $-16,%rsp
    call __ghost_start
    ud2
.section .note.GNU-stack,"",@progbits
.section .data.ghost_anchor,"aw"
.byte 0
