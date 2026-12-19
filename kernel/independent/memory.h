#ifndef GHOST_MEMORY_H
#define GHOST_MEMORY_H
#include <stdint.h>
int physical_init(uint32_t info);
unsigned physical_atomic_mode(void);
uintptr_t physical_alloc(void);
/* Permanent reservation: no ordinary free, lifetime until reboot. */
uintptr_t physical_pin_run(unsigned pages);
#ifdef GHOST_HW_LAB
int physical_pin_test(void);
#endif
int physical_alloc_batch(uintptr_t *,unsigned);
int physical_free_batch(const uintptr_t *,unsigned);
unsigned physical_cache_stat(unsigned,unsigned);
void physical_table_pool_init(unsigned);
int physical_table_alloc4(uintptr_t *);
int physical_table_free_batch(const uintptr_t *,unsigned);
unsigned physical_table_stat(unsigned,unsigned);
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
enum {MEM_CORRUPT_PAGE=1,MEM_CORRUPT_REDZONE=2,MEM_CORRUPT_SLAB=3,MEM_CORRUPT_METADATA=4};
_Noreturn void memory_corruption(unsigned reason);
#endif
