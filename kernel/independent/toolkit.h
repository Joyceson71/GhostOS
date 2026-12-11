#ifndef GHOST_TOOLKIT_H
#define GHOST_TOOLKIT_H
#define GUI_CLIENT
#include "gui.h"
#include <stddef.h>
#define BG 0x21192du
#define INK 0xe6ddffu
#define ACCENT 0x6f409du
#define OK 0x29614du
int64_t sys(uint64_t n,uint64_t a,uint64_t b,uint64_t c);
_Noreturn void quit(unsigned status);
void must(int ok);
unsigned slen(const char *s);
void logmsg(const char *s);
unsigned window(unsigned w,unsigned h,const char *title);
void fill(unsigned id,unsigned x,unsigned y,unsigned w,unsigned h,unsigned rgb);
void label(unsigned id,unsigned x,unsigned y,const char *s,unsigned rgb);
void button(unsigned id,unsigned x,unsigned y,unsigned w,const char *s,unsigned color);
void show(unsigned id);
void next_event(unsigned id,struct gui_event *e);
int clicked(const struct gui_event *e,unsigned *down,unsigned x,unsigned y,unsigned w,unsigned h);
int openfile(const char *path,unsigned flags);
int launch(unsigned app,const char *path);
#endif
