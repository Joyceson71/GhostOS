#ifndef GHOST_KASAN_H
#define GHOST_KASAN_H
#include <stdint.h>
#ifdef GHOST_KASAN
void kasan_page_live(uintptr_t);
void kasan_page_dead(uintptr_t);
void kasan_slab_page(uintptr_t,unsigned);
void kasan_slab_live(unsigned,unsigned,unsigned);
void kasan_slab_dead(unsigned,unsigned,unsigned);
_Noreturn void kasan_panic(uintptr_t,uintptr_t,unsigned,unsigned);
#else
static inline void kasan_page_live(uintptr_t p){(void)p;}
static inline void kasan_page_dead(uintptr_t p){(void)p;}
static inline void kasan_slab_page(uintptr_t p,unsigned i){(void)p;(void)i;}
static inline void kasan_slab_live(unsigned i,unsigned o,unsigned n){(void)i;(void)o;(void)n;}
static inline void kasan_slab_dead(unsigned i,unsigned o,unsigned n){(void)i;(void)o;(void)n;}
#endif
#endif
