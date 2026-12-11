#ifndef GHOST_PAGING_H
#define GHOST_PAGING_H
#include <stdint.h>
int paging_protect(void);
uintptr_t paging_framebuffer(uint64_t phys,uint64_t bytes);
uintptr_t paging_usb_mmio(uint64_t phys,uint64_t bytes);
uintptr_t paging_hda_mmio(uint64_t phys,uint64_t bytes);
uintptr_t paging_storage_mmio(unsigned which,uint64_t phys,uint64_t bytes);
uintptr_t paging_apic_mmio(unsigned which,uint64_t phys);
uintptr_t paging_smp_root(void);
int paging_smp_trampoline(unsigned executable);
struct user_space { uintptr_t root,l3,l2,l1; unsigned busy; };
int paging_space_create(struct user_space *,uintptr_t code,uintptr_t stack,uintptr_t data);
int paging_space_shared(struct user_space *,uintptr_t frame);
int paging_space_enter(struct user_space *);
int paging_mp_space(struct user_space *);
int paging_space_destroy(struct user_space *);
int paging_user_leave(struct user_space *);
int paging_probe_map(uintptr_t frame);
void paging_invalidate(uintptr_t addr);
#endif
