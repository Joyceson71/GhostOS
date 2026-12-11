OUTPUT_FORMAT(elf64-x86-64)
ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 1M;
    .multiboot ALIGN(8) : { KEEP(*(.multiboot)) } :text
    .text ALIGN(4K) : { __text_start = .; *(.text.boot) *(.text .text.*) . = ALIGN(4K); __text_end = .; } :text
    .rodata ALIGN(4K) : { __ro_start = .; *(.rodata .rodata.*) . = ALIGN(4K); __ro_end = .; } :text
    .stacksecret ALIGN(4K) : { KEEP(*(.stacksecret)) . = ALIGN(4K); } :data
    .data ALIGN(4K) : { *(.data .data.*) } :data
    .bss ALIGN(4K) (NOLOAD) : { *(.bss .bss.*) *(COMMON) } :data
    /DISCARD/ : { *(.eh_frame*) *(.comment) *(.note*) }
    __image_end = .;
    ASSERT(. < 16M, "Bootstrap image exceeds reserved low memory")
}
