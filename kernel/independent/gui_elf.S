.section .rodata.gui_elf,"a"
.global gui_elf_start,gui_elf_end
gui_elf_start:
.incbin GUI_ELF_PATH
gui_elf_end:
.section .note.GNU-stack,"",@progbits
