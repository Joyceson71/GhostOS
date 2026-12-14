#ifndef GHOST_MP_SCHED_H
#define GHOST_MP_SCHED_H
#include <stdint.h>
int mp_cpu_init(unsigned cpu);
int mp_step(unsigned cpu);
void mp_idle_wait(unsigned);
void mp_perf_status(void);
int mp_run(void);
int mp_run_scale(void);
void mp_status(void);
int mp_syscall(uint64_t *frame);
void mp_fault(uint64_t *frame);
void mp_timer(uint64_t *frame);
void mp_timer_entry(void);
int mp_test(void);
int mp_idle(void);
int mp_run_elf(const uint8_t *,unsigned,uint64_t);
int mp_run_threads(const uint8_t *,unsigned,uint64_t);
int mp_run_lifecycle(const uint8_t *,unsigned,uint64_t);
int mp_run_processes(const uint8_t *,unsigned,uint64_t);
struct ghost_startup;
int mp_run_sdk(const uint8_t *,unsigned,const struct ghost_startup *);
#endif
