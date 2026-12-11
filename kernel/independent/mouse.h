#ifndef GHOST_MOUSE_H
#define GHOST_MOUSE_H
#include <stdint.h>
struct mouse_state {int x,y;unsigned buttons;uint64_t packets;};
void mouse_configure(unsigned width,unsigned height);
void mouse_decode(uint8_t byte);
struct mouse_state mouse_position(void);
int mouse_test(void);
int mouse_init(void);
int mouse_ready(void);
void mouse_irq_entry(void);
void mouse_interrupt(void);
uint64_t mouse_irqs(void);
int mouse_next_event(struct mouse_state *event);
void mouse_discard_events(void);
unsigned mouse_event_drops(void);
void mouse_move(int dx,int dy,unsigned buttons);
#endif
