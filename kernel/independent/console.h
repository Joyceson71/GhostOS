#ifndef GHOST_CONSOLE_H
#define GHOST_CONSOLE_H
#include <stdint.h>
#include <stddef.h>
void serial_init(void);
void serial(const char *s);
void console_byte(uint8_t c);
uint8_t console_get(void);
void console_text(const uint8_t *s,size_t n);
void console_number(uint64_t n);
#endif
