#ifndef GHOST_MEMORY_H
#define GHOST_MEMORY_H
#include <stdint.h>
int physical_init(uint32_t info);
uintptr_t physical_alloc(void);
int physical_free(uintptr_t addr);
unsigned physical_available(void);
#endif
