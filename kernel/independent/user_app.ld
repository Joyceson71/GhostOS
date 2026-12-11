OUTPUT_FORMAT(elf64-x86-64)
ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x40000000;
    .text : { *(.text .text.*) *(.rodata .rodata.*) } :code
    ASSERT(SIZEOF(.text) <= 4096, "User text too large")
    . = 0x40004000;
    .data : { KEEP(*(.data.ghost_anchor)) *(.data .data.*) } :data
    .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) } :data
    ASSERT(. <= 0x40005000, "User data too large")
    /DISCARD/ : { *(.note*) *(.comment) *(.eh_frame*) }
}
