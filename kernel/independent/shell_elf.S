.section .rodata.shell_elf,"a"
.global shell_elf_start,shell_elf_end
shell_elf_start:
.incbin SHELL_ELF_PATH
shell_elf_end:
.section .note.GNU-stack,"",@progbits
