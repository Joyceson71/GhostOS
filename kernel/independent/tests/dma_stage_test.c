#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "dma_stage.h"
static unsigned calls,fail_at,batch_fails,release_fails,live;
static uintptr_t alloc(void){
    if(++calls==fail_at)return 0;
    unsigned bit=1u<<(calls-1);
    assert(!(live&bit));live|=bit;
    return (uintptr_t)calls*4096;
}
static int batch(uintptr_t *out,unsigned n){
    if(batch_fails)return 0;
    for(unsigned i=0;i<n;i++)out[i]=(uintptr_t)(32+i)*4096;
    return 1;
}
static int release(uintptr_t p){
    unsigned bit=1u<<((unsigned)(p/4096)-1);
    assert(live&bit);
    if(release_fails)return 0;
    live&=~bit;return 1;
}
static void reset(void){calls=fail_at=batch_fails=release_fails=live=0;}
int main(void){
    struct dma_stage sentinel,out;
    memset(&sentinel,0xa5,sizeof sentinel);
    for(unsigned i=1;i<=2;i++){
        reset();fail_at=i;out=sentinel;
        assert(dma_stage_claim(2,8,&out,alloc,batch,release)==0);
        assert(!live&&!memcmp(&out,&sentinel,sizeof out));
    }
    reset();batch_fails=1;out=sentinel;
    assert(dma_stage_claim(2,8,&out,alloc,batch,release)==0);
    assert(!live&&!memcmp(&out,&sentinel,sizeof out));
    reset();batch_fails=1;release_fails=1;out=sentinel;
    assert(dma_stage_claim(1,1,&out,alloc,batch,release)==-1);
    assert(live==1&&!memcmp(&out,&sentinel,sizeof out));
    reset();out=sentinel;
    assert(dma_stage_claim(9,1,&out,alloc,batch,release)==0);
    assert(dma_stage_claim(0,0,&out,alloc,batch,release)==0);
    assert(!calls&&!memcmp(&out,&sentinel,sizeof out));
    assert(dma_stage_claim(0,1,&out,alloc,batch,release)==1);
    assert(!live&&!out.tables[0]&&out.data[0]==32*4096);
    reset();
    assert(dma_stage_claim(2,8,&out,alloc,batch,release)==1);
    assert(live==3&&out.tables[0]==4096&&out.tables[1]==8192);
    for(unsigned i=0;i<8;i++)assert(out.data[i]==(32+i)*4096);
    assert(release(out.tables[0])&&release(out.tables[1])&&!live);
    puts("DMA unpublished table/data transaction and rollback fixtures PASS");
}
