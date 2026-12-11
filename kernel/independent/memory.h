#ifndef GHOST_MEMORY_H
#define GHOST_MEMORY_H
#include <stdint.h>
int physical_init(uint32_t info);
uintptr_t physical_alloc(void);
int physical_free(uintptr_t addr);
unsigned physical_available(void);
#define PHYS_ZONE_LOW 0u
#define PHYS_ZONE_NORMAL 1u
uintptr_t physical_alloc_zone(unsigned);
unsigned physical_zone_available(unsigned);
unsigned physical_pressure(void);
void *slab_alloc(unsigned);
int slab_free(void *);
int slab_test(void);
int memory_audit(void);
#endif
