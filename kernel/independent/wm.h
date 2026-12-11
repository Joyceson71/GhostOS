#ifndef GHOST_WM_H
#define GHOST_WM_H
#include "mouse.h"
void wm_init(unsigned width,unsigned height,struct mouse_state initial);
void wm_mouse(struct mouse_state event);
void wm_key(uint8_t key);
void wm_resync(struct mouse_state state);
void wm_draw(void);
int wm_test(void);
#endif
