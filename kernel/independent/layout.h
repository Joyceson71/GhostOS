#ifndef GHOST_LAYOUT_H
#define GHOST_LAYOUT_H
#include <stdint.h>
#define KERNEL_BASE UINT64_C(0xffffffff80000000)
extern uintptr_t kernel_virtual_base;
#define KERNEL_SLIDE_MAX (255ULL << 21)
/* Only for statically linked kernel objects, not arbitrary user pointers,
 * MMIO virtual addresses or allocator frames. */
static inline uintptr_t kernel_phys(const volatile void *p){
    return (uintptr_t)p-kernel_virtual_base;
}
#endif
