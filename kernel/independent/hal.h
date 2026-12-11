#ifndef GHOST_HAL_H
#define GHOST_HAL_H
#include <stdint.h>
static inline void hal_out8(uint16_t p,uint8_t v){__asm__ volatile("outb %0,%1"::"a"(v),"Nd"(p):"memory");}
static inline void hal_out16(uint16_t p,uint16_t v){__asm__ volatile("outw %0,%1"::"a"(v),"Nd"(p):"memory");}
static inline void hal_out32(uint16_t p,uint32_t v){__asm__ volatile("outl %0,%1"::"a"(v),"Nd"(p):"memory");}
static inline uint8_t hal_in8(uint16_t p){uint8_t v;__asm__ volatile("inb %1,%0":"=a"(v):"Nd"(p):"memory");return v;}
static inline uint16_t hal_in16(uint16_t p){uint16_t v;__asm__ volatile("inw %1,%0":"=a"(v):"Nd"(p):"memory");return v;}
static inline uint32_t hal_in32(uint16_t p){uint32_t v;__asm__ volatile("inl %1,%0":"=a"(v):"Nd"(p):"memory");return v;}
static inline void hal_wait(void){hal_out8(0x80,0);}
static inline void hal_barrier(void){__asm__ volatile("mfence":::"memory");}
static inline void hal_irq_window(void){__asm__ volatile("sti; pause; cli":::"memory");}
#endif
