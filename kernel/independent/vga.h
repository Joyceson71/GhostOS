#ifndef GHOST_VGA_H
#define GHOST_VGA_H
#include <stdint.h>
int vga_init(void);
void vga_byte(uint8_t c);
int vga_ready(void);
#endif
