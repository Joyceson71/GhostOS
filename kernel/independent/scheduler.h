#ifndef GHOST_SCHEDULER_H
#define GHOST_SCHEDULER_H
#include <stdint.h>
typedef void (*thread_fn)(void *);
void scheduler_init(void);
unsigned thread_create(thread_fn entry,void *arg);
void thread_yield(void);
_Noreturn void thread_exit(void);
int thread_done(unsigned id);
int thread_reap(unsigned id);
int scheduler_test(void);
_Noreturn void scheduler_fault(void);
#endif
