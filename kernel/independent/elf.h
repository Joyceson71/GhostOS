#ifndef GHOST_ELF_H
#define GHOST_ELF_H
#include <stdint.h>
#include <stddef.h>
struct elf_image {
    const uint8_t *code,*data;
    size_t code_size,data_size;
    uintptr_t entry;
    size_t data_mem_size;
};
int elf_validate(const uint8_t *bytes,size_t size,struct elf_image *out);
#endif
