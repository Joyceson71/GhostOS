OUTPUT_FORMAT(elf64-x86-64)
ENTRY(_start)
KERNEL_BASE = 0xffffffff80000000;
PHDRS {
    boot PT_LOAD FLAGS(5);
    bootdata PT_LOAD FLAGS(6);
    text PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 1M;
    .multiboot ALIGN(8) : { KEEP(*(.multiboot)) } :boot
    .boottext ALIGN(4K) : { *(.text.boot) *(.rodata.boot) } :boot
    .kaslr ALIGN(8) : { KEEP(*(.kaslr)) } :boot
    .bootbss ALIGN(4K) (NOLOAD) : { *(.bss.boot) } :bootdata
    . = ALIGN(4K);
    __kernel_phys_start = .;
    . += KERNEL_BASE;
    .text ALIGN(4K) : AT(ADDR(.text) - KERNEL_BASE) { __text_start = .; *(.text .text.*) . = ALIGN(4K); __text_end = .; } :text
    .rodata ALIGN(4K) : AT(ADDR(.rodata) - KERNEL_BASE) { __ro_start = .; *(.rodata .rodata.*) . = ALIGN(4K); __ro_end = .; } :text
    .stacksecret ALIGN(4K) : AT(ADDR(.stacksecret) - KERNEL_BASE) { KEEP(*(.stacksecret)) . = ALIGN(4K); } :data
    .layoutsecret ALIGN(4K) : AT(ADDR(.layoutsecret) - KERNEL_BASE) { KEEP(*(.layoutsecret)) . = ALIGN(4K); } :data
    .data ALIGN(4K) : AT(ADDR(.data) - KERNEL_BASE) { *(.data .data.*) } :data
    .bss ALIGN(4K) (NOLOAD) : AT(ADDR(.bss) - KERNEL_BASE) { *(.bss .bss.*) *(COMMON) . = ALIGN(4K); } :data
    /DISCARD/ : { *(.eh_frame*) *(.comment) *(.note*) }
    __image_end = .;
    __boot_stack_phys_top = stack_top - KERNEL_BASE;
    ASSERT(. - KERNEL_BASE < 16M, "Bootstrap image exceeds reserved low memory")
}
