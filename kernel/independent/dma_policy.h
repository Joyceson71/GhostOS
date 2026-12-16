#ifndef GHOST_DMA_POLICY_H
#define GHOST_DMA_POLICY_H
#include <stdint.h>
#define DMA_STATIC_MAX 64u
#define DMA_STATIC_LOW 0x100000u
#define DMA_STATIC_HIGH 0x1000000u
/* Validate the entire mapping plan before any DTE/PTE is published.
 * The caller translates kernel pointers first; this helper is pure. */
struct dma_plan_page {uintptr_t address;unsigned permissions;};
static inline int dma_plan_valid(const struct dma_plan_page *p,unsigned n){
    if(!p||!n||n>DMA_STATIC_MAX)return 0;
    for(unsigned i=0;i<n;i++){
        if(p[i].address<DMA_STATIC_LOW||p[i].address>=DMA_STATIC_HIGH||
           (p[i].address&4095)||!p[i].permissions||p[i].permissions>3)return 0;
        for(unsigned j=0;j<i;j++)if(p[i].address==p[j].address)return 0;
    }
    return 1;
}
/* Hardware ring offsets must be validated before arithmetic or access. */
static inline int dma_ring_offset(uint64_t offset){
    return offset<4096&&!(offset&15);
}
#endif
