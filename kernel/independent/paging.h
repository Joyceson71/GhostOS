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
struct user_space { uintptr_t root,l3,l2,l1; unsigned busy; unsigned heap_pages; uint64_t regions; unsigned demand_faults,cow_faults,thread_peak; };
int paging_space_create(struct user_space *,uintptr_t code,uintptr_t stack,uintptr_t data);
int paging_space_shared(struct user_space *,uintptr_t frame);
int paging_space_enter(struct user_space *);
int paging_mp_space(struct user_space *);
int paging_space_destroy(struct user_space *);
int paging_user_leave(struct user_space *);
int paging_probe_map(uintptr_t frame);
void paging_invalidate(uintptr_t addr);
#define VM_HEAP_BASE 0x40010000ULL
#define VM_MAP_BASE 0x40030000ULL
#define VM_HEAP_MAX 32u
#define VM_MAP_MAX 32u
int paging_vm_fault(struct user_space *,uintptr_t,uint64_t);
uint64_t paging_vm_heap(struct user_space *,uint64_t);
uint64_t paging_vm_map(struct user_space *,uint64_t,uint64_t);
int paging_vm_unmap(struct user_space *,uint64_t,uint64_t);
int paging_vm_access(struct user_space *,uintptr_t,uint64_t,int);
int paging_vm_test(void);
int paging_thread_stack(struct user_space *,unsigned);
int paging_thread_enter(struct user_space *);
int paging_thread_leave(struct user_space *);
int paging_thread_access(struct user_space *,uintptr_t,uint64_t);
int paging_image_map(struct user_space *,uintptr_t,const uint8_t *,uint64_t,uint64_t,int);
int paging_image_access(const struct user_space *,uintptr_t,uint64_t,int);
int paging_image_reloc(struct user_space *,uintptr_t,uint64_t);
int paging_library_clear(struct user_space *);
unsigned paging_cache_stat(unsigned);
#endif
