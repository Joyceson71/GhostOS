.section .rodata.user_elf,"a"
.global user_elf_start,user_elf_end
user_elf_start:
.incbin USER_ELF_PATH
user_elf_end:
.section .note.GNU-stack,"",@progbits
