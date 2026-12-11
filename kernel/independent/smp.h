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
#endif
