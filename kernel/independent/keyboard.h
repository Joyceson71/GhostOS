#ifndef GHOST_KEYBOARD_H
#define GHOST_KEYBOARD_H
#include <stdint.h>
int keyboard_init(void);
void keyboard_irq_entry(void);
void keyboard_interrupt(void);
int keyboard_get(uint8_t *out);
uint64_t keyboard_irqs(void);
unsigned keyboard_drops(void);
int keyboard_ready(void);
int keyboard_test(void);
#endif
