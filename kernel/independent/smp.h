#ifndef GHOST_SMP_H
#define GHOST_SMP_H
#include <stdint.h>
unsigned smp_online_count(void);
void smp_boot_info(uint32_t info);
int smp_start(void);
int smp_run(void);
void smp_status(void);
int smp_test(void);
void smp_irq_entry(void);
void smp_interrupt(void);
unsigned smp_cpu_index(void);
int smp_ready(void);
int smp_wake(unsigned i);
int smp_sched_wake(unsigned i);
void smp_sched_interrupt(void);
void smp_sched_irq_entry(void);
int smp_latency(void);
void smp_latency_interrupt(void);
void smp_latency_irq_entry(void);
int smp_tlb_test(void);
void smp_tlb_interrupt(void);
void smp_tlb_irq_entry(void);
#endif
