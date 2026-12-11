#ifndef GHOST_GUI_H
#define GHOST_GUI_H
#include <stdint.h>
#define GUI_FIRST 22
#define GUI_LAST 27
#define GUI_CREATE 22
#define GUI_FILL 23
#define GUI_PRESENT 24
#define GUI_EVENT 25
#define GUI_DESTROY 26
#define GUI_TEXT 27
#define GUI_FOCUS 1
#define GUI_POINTER 2
#define GUI_KEY 3
#define GUI_CLOSE 4
#define GUI_RESYNC 5
struct gui_rect {uint32_t x,y,w,h,rgb;};
struct gui_event {uint32_t type,x,y,value;};
struct gui_text {uint32_t x,y,rgb;char text[24];};
#ifndef GUI_CLIENT
#include "mouse.h"
struct process;
void gui_begin(unsigned w,unsigned h,struct mouse_state initial);
void gui_end(void);
void gui_finish(struct process *p);
int64_t gui_call(struct process *p,uint64_t n,uint64_t a,uint64_t b,uint64_t c);
void gui_mouse(struct mouse_state event);
void gui_key(uint8_t key);
void gui_resync(struct mouse_state state);
int gui_dirty(void);
void gui_draw(void);
unsigned gui_count(void);
int gui_test(void);
#endif
#endif
