#ifndef GHOST_GRAPHICS_H
#define GHOST_GRAPHICS_H
#include <stdint.h>
int graphics_init(uint32_t info);
int graphics_ready(void);
void graphics_console(uint8_t c);
int graphics_desktop(void);
unsigned graphics_width(void);
unsigned graphics_height(void);
#endif
