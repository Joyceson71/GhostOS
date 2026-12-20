#ifndef GHOST_DMA_STAGE_H
#define GHOST_DMA_STAGE_H
#include <stdint.h>
#define DMA_STAGE_MAX 8u
/* Unpublished reservation transaction. The batch callback must be
 * all-or-nothing; an unsuccessful allocation leaves caller output intact.
 * The release callback is only used before any hardware pointer is published. */
struct dma_stage {uintptr_t tables[DMA_STAGE_MAX],data[DMA_STAGE_MAX];};
static inline int dma_stage_claim(unsigned tables,unsigned n,struct dma_stage *out,
                                  uintptr_t (*alloc)(void),
                                  int (*batch)(uintptr_t *,unsigned),
                                  int (*release)(uintptr_t)){
    if(tables>DMA_STAGE_MAX||!n||n>DMA_STAGE_MAX||!out||!alloc||!batch||!release)return 0;
    struct dma_stage temp={0};
    unsigned claimed=0;
    for(;claimed<tables;claimed++){
        temp.tables[claimed]=alloc();
        if(!temp.tables[claimed])break;
    }
    if(claimed==tables&&batch(temp.data,n)){
        *out=temp;
        return 1;
    }
    int ok=1;
    while(claimed)if(!release(temp.tables[--claimed]))ok=0;
    return ok?0:-1; /* rollback invariant failure is fatal to the caller */
}
#endif
