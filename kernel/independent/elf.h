#ifndef GHOST_ELF_H
#define GHOST_ELF_H
#include <stdint.h>
#include <stddef.h>
#include "sdk/include/ghost_abi.h"
#define ELF_SEG_MAX GHOST_ABI_SEGMENT_MAX
#define ELF_RX_BASE GHOST_ABI_WIDE_RX
#define ELF_RW_BASE GHOST_ABI_WIDE_RW
#define ELF_LIB_BIAS GHOST_ABI_LIBRARY_BIAS
#define ELF_RELOC_MAX 64u
struct elf_reloc {uintptr_t address;uint64_t value;};
struct elf_image {
    const uint8_t *code,*data;
    size_t code_size,data_size;
    uintptr_t entry;
    size_t data_mem_size;
    unsigned extended,dynamic,linked,reloc_count;
    uintptr_t code_addr,data_addr,dyn_addr;
    size_t dyn_size;
    const uint8_t *lib_code,*lib_data;
    size_t lib_code_size,lib_data_size,lib_mem_size;
    struct elf_reloc reloc[ELF_RELOC_MAX];
};
int elf_validate(const uint8_t *bytes,size_t size,struct elf_image *out);
int elf_link(struct elf_image *,const uint8_t *,size_t);
#endif
