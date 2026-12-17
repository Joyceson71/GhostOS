#ifndef GHOST_SPIN_GUARD_H
#define GHOST_SPIN_GUARD_H
/* Non-recursive x86 spin guard. Callers must establish IRQ/preemption policy
 * before taking it. No allocator, scheduler or MMIO work is done here. */
struct spin_guard {unsigned held;};
static inline void spin_guard_lock(struct spin_guard *g){
    while(__atomic_exchange_n(&g->held,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&g->held,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static inline void spin_guard_unlock(struct spin_guard *g){
    __atomic_store_n(&g->held,0,__ATOMIC_RELEASE);
}
#endif
