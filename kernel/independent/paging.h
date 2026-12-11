#ifndef GHOST_PAGING_H
#define GHOST_PAGING_H
#include <stdint.h>
int paging_protect(void);
int paging_user_enter(uintptr_t code,uintptr_t stack);
void paging_user_leave(void);
#endif
