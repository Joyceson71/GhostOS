.section .rodata.workspace,"a"
.global desktop_elf_start,desktop_elf_end,files_elf_start,files_elf_end,editor_elf_start,editor_elf_end
desktop_elf_start:
.incbin DESKTOP_ELF
desktop_elf_end:
files_elf_start:
.incbin FILES_ELF
files_elf_end:
editor_elf_start:
.incbin EDITOR_ELF
editor_elf_end:
.section .note.GNU-stack,"",@progbits
