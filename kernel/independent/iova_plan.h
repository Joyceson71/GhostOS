#ifndef GHOST_IOVA_PLAN_H
#define GHOST_IOVA_PLAN_H
#include <stdint.h>
#define IOVA_PAGE_SIZE 4096u
#define IOVA_MAX_PAGES 1024u
#define IOVA_WORDS (IOVA_MAX_PAGES/64u)
/* Pure reservation metadata. Caller owns serialization; freeing a hardware
 * mapping requires device quiescence and a completed invalidation first.
 * This module does not touch page tables, MMIO or device registers. */
struct iova_window {uint64_t base;unsigned pages;};
struct iova_occupancy {uint64_t words[IOVA_WORDS];};
static inline int iova_window_valid(struct iova_window w){
    return w.pages&&w.pages<=IOVA_MAX_PAGES&&!(w.base&(IOVA_PAGE_SIZE-1))&&
           w.base<=UINT64_MAX-(uint64_t)w.pages*IOVA_PAGE_SIZE;
}
static inline int iova_used(const struct iova_occupancy *b,unsigned i){
    return (b->words[i/64]>>(i%64))&1u;
}
static inline void iova_mark(struct iova_occupancy *b,unsigned i){
    b->words[i/64]|=UINT64_C(1)<<(i%64);
}
/* Do not modify output on exhaustion. Scatter placement is deterministic. */
static inline int iova_pick_scatter(struct iova_window w,const struct iova_occupancy *b,unsigned n,unsigned *out){
    if(!iova_window_valid(w)||!b||!out||!n||n>w.pages)return 0;
    unsigned free=0;
    for(unsigned i=0;i<w.pages;i++)if(!iova_used(b,i))free++;
    if(free<n)return 0;
    for(unsigned i=0,j=0;i<w.pages&&j<n;i++)if(!iova_used(b,i))out[j++]=i;
    return 1;
}
/* Contiguous placement honors absolute IOVA alignment and an optional
 * power-of-two boundary (in pages), e.g. a controller segment boundary. */
static inline int iova_pick_extent(struct iova_window w,const struct iova_occupancy *b,
                                   unsigned n,unsigned alignment,unsigned boundary,unsigned *out){
    if(!iova_window_valid(w)||!b||!out||!n||n>w.pages||!alignment||
       (alignment&(alignment-1))||(boundary&&(boundary&(boundary-1)))||(boundary&&n>boundary))return 0;
    uint64_t first=w.base/IOVA_PAGE_SIZE;
    for(unsigned i=0;i<=w.pages-n;i++){
        uint64_t start=first+i,last=start+n-1;
        if(start%alignment||(boundary&&start/boundary!=last/boundary))continue;
        unsigned j=0;
        for(;j<n;j++)if(iova_used(b,i+j))break;
        if(j==n){*out=i;return 1;}
    }
    return 0;
}
#endif
