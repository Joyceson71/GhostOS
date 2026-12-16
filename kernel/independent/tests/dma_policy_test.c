#include <assert.h>
#include <stdio.h>
#include "dma_policy.h"
int main(void){
    struct dma_plan_page p[DMA_STATIC_MAX];
    for(unsigned i=0;i<DMA_STATIC_MAX;i++)p[i]=(struct dma_plan_page){0x100000u+4096u*i,(i%3)+1};
    assert(dma_plan_valid(p,DMA_STATIC_MAX));
    assert(!dma_plan_valid(0,1)&&!dma_plan_valid(p,0)&&!dma_plan_valid(p,DMA_STATIC_MAX+1));
    struct dma_plan_page old=p[63];
    p[63]=p[0];assert(!dma_plan_valid(p,64));
    p[63]=old;p[63].address=0x1000000;assert(!dma_plan_valid(p,64));
    p[63]=old;p[63].address=0x100001;assert(!dma_plan_valid(p,64));
    p[63]=old;p[63].permissions=4;assert(!dma_plan_valid(p,64));
    p[63]=old;p[63].permissions=0;assert(!dma_plan_valid(p,64));
    p[63]=old;assert(dma_plan_valid(p,64));
    for(unsigned i=0;i<4096;i++)assert(dma_ring_offset(i)==(!(i&15)));
    assert(!dma_ring_offset(4096)&&!dma_ring_offset(UINT64_MAX));
    puts("DMA plan bounds, duplicate/permission rejection and ring offset fixtures PASS");
}
