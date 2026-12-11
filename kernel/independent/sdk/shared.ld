OUTPUT_FORMAT(elf64-x86-64)
PHDRS { text PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); dyn PT_DYNAMIC FLAGS(6); }
SECTIONS {
 . = 0x1000;
 .text : { *(.text .text.*) *(.rodata .rodata.*) *(.plt .plt.*) } :text
 .hash : { *(.hash) } :text
 .dynsym : { *(.dynsym) } :text
 .dynstr : { *(.dynstr) } :text
 .rela.dyn : { *(.rela.*) } :text
 ASSERT(. <= 0x9000, "RX too large")
 . = 0x10000;
 .data : { *(.data .data.*) *(.got .got.*) } :data
 .dynamic : { *(.dynamic) } :data :dyn
 .bss : { *(.bss .bss.*) *(COMMON) } :data
 ASSERT(. <= 0x18000, "RW too large")
 /DISCARD/ : { *(.note*) *(.comment) *(.eh_frame*) }
}
