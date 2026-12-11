#ifndef GHOST_GRAPHICS_H
#define GHOST_GRAPHICS_H
#include <stdint.h>
#include <stddef.h>
int graphics_init(uint32_t info);
int graphics_ready(void);
void graphics_console(uint8_t c);
int graphics_desktop(void);
unsigned graphics_width(void);
unsigned graphics_height(void);
void graphics_rect(int x,int y,int w,int h,uint32_t rgb);
void graphics_text(int x,int y,const char *s,unsigned scale,uint32_t rgb);
uint8_t graphics_glyph(char c,unsigned y);
void graphics_blit(int x,int y,unsigned w,unsigned h,const uint32_t *rgb);
int graphics_apps(const uint8_t *image,size_t size);
int graphics_workspace(const uint8_t *image,size_t size);
#endif
