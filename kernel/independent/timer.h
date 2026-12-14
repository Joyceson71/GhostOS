#ifndef GHOST_TIMER_H
#define GHOST_TIMER_H
#include <stdint.h>
/* Bootstrap single-CPU 8259/PIT support; IRQ0 and IRQ1. */
int timer_test(void);
void timer_idle_poll(void);
uint64_t timer_clock_hz(void);
uint64_t timer_clock_ns(void);
extern volatile uint64_t timer_idle_events;
int pic_keyboard_enable(void);
int pic_mouse_enable(void);
int timer_schedule_enable(void);
int timer_schedule_disable(void);
extern void timer_irq_entry(void);
extern void pic_spurious7_entry(void);
extern void pic_spurious15_entry(void);
extern volatile uint64_t timer_ticks;
#endif
