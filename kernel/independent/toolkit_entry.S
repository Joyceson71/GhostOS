.section .text,"ax"
.global _start
_start:
    call app_main
    ud2
.section .note.GNU-stack,"",@progbits
