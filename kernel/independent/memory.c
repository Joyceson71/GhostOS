#include "memory.h"
/* Bootstrap allocator: only RAM in the current first-GiB identity map.
 * Reserved low memory covers the linked kernel, GDT, stack and page tables. */
#define PAGE 4096u
#define LIMIT 0x40000000u
#define LOW 0x1000000u
#define COUNT (LIMIT/PAGE)
static uint8_t eligible[COUNT/8], used[COUNT/8];
static unsigned available,allocator_lock,zone_free[2];
#define ZONE_SPLIT (0x4000000u/PAGE)
static unsigned zone(unsigned i){return i<ZONE_SPLIT?0:1;}
static void lock(void){
    while(__atomic_exchange_n(&allocator_lock,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&allocator_lock,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void unlock(void){__atomic_store_n(&allocator_lock,0,__ATOMIC_RELEASE);}
static int bit(const uint8_t *map,unsigned i) {return (map[i/8]>>(i%8))&1;}
static void mark(uint8_t *map,unsigned i,int value) {
    uint8_t mask=(uint8_t)(1u<<(i%8));
    if(value)map[i/8]|=mask;else map[i/8]&=(uint8_t)~mask;
}
static void region(uint64_t base,uint64_t length,int permit) {
    if(!length||base>=LIMIT)return;
    uint64_t end=length>LIMIT-base?LIMIT:base+length;
    /* Only whole available pages; exclude any page touched by reservations. */
    uint64_t first=permit?(base+PAGE-1)/PAGE:base/PAGE;
    uint64_t last=permit?end/PAGE:(end+PAGE-1)/PAGE;
    for(;first<last;first++)mark(eligible,(unsigned)first,permit);
}
struct mmap_entry {uint64_t base,length;uint32_t type,reserved;};
int physical_init(uint32_t info) {
    const uint8_t *start=(const uint8_t *)(uintptr_t)info;
    uint32_t total=*(const uint32_t *)start;
    const uint32_t *mmap=0;
    /* Caller has validated the general Multiboot tag bounds. */
    for(uint32_t off=8;off<=total-8;) {
        const uint32_t *tag=(const uint32_t *)(start+off);
        if(tag[0]==0)break;
        if(tag[0]==3)return 0; /* No module payloads supported yet. */
        if(tag[0]==6){if(mmap)return 0;mmap=tag;}
        off+=(tag[1]+7)&~7u;
    }
    if(!mmap||mmap[1]<16||mmap[2]<24||(mmap[2]&7)||mmap[3]||
       (mmap[1]-16)%mmap[2]||mmap[1]==16)return 0;
    for(unsigned i=0;i<sizeof eligible;i++){eligible[i]=0;used[i]=0;}
    for(int pass=0;pass<2;pass++) {
        for(uint32_t off=16;off<mmap[1];off+=mmap[2]){
            const struct mmap_entry *entry=(const struct mmap_entry *)((const uint8_t *)mmap+off);
            if((entry->type==1)==(pass==0))region(entry->base,entry->length,pass==0);
        }
    }
    region(0,LOW,0);
    region(info,total,0);
    available=zone_free[0]=zone_free[1]=0;
    for(unsigned i=0;i<COUNT;i++)if(bit(eligible,i)){available++;zone_free[zone(i)]++;}
    return available>=2;
}
static uintptr_t alloc_range(unsigned start,unsigned end){
    lock();
    for(unsigned i=start;i<end;i++)
        if(bit(eligible,i)&&!bit(used,i)){
            mark(used,i,1);available--;zone_free[zone(i)]--;unlock();
            volatile uint8_t *p=(volatile uint8_t *)(uintptr_t)(i*PAGE);
            for(unsigned j=0;j<PAGE;j++)p[j]=0;
            return (uintptr_t)p;
        }
    unlock();return 0;
}
uintptr_t physical_alloc(void){return alloc_range(LOW/PAGE,COUNT);}
uintptr_t physical_alloc_zone(unsigned z){
    if(z>1)return 0;
    return alloc_range(z?ZONE_SPLIT:LOW/PAGE,z?COUNT:ZONE_SPLIT);
}
unsigned physical_zone_available(unsigned z){
    if(z>1)return 0;
    lock();unsigned n=zone_free[z];unlock();return n;
}
unsigned physical_pressure(void){
    lock();unsigned n=available;unlock();
    return n<16?2:n<64?1:0;
}
int physical_free(uintptr_t addr) {
    if(addr<LOW||addr>=LIMIT||(addr&(PAGE-1)))return 0;
    unsigned i=(unsigned)(addr/PAGE);
    lock();
    if(!bit(eligible,i)||!bit(used,i)){unlock();return 0;}
    mark(used,i,0);available++;zone_free[zone(i)]++;unlock();return 1;
}
unsigned physical_available(void){lock();unsigned n=available;unlock();return n;}

/* Small-object allocator. Metadata lives outside allocated objects;
 * empty slabs release their backing page immediately. */
#define SLABS 32u
struct slab {uintptr_t page;unsigned size,live;uint64_t bits[2];};
static struct slab slabs[SLABS];
static unsigned slab_guard;
static void slab_lock(void){
    while(__atomic_exchange_n(&slab_guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&slab_guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void slab_unlock(void){__atomic_store_n(&slab_guard,0,__ATOMIC_RELEASE);}
void *slab_alloc(unsigned bytes){
    if(!bytes||bytes>512)return 0;
    unsigned size=32;while(size<bytes)size*=2;
    slab_lock();unsigned idx=SLABS,empty=SLABS;
    for(unsigned i=0;i<SLABS;i++){
        if(!slabs[i].page){if(empty==SLABS)empty=i;}
        else if(slabs[i].size==size&&slabs[i].live<PAGE/size){idx=i;break;}
    }
    if(idx==SLABS){
        if(empty==SLABS){slab_unlock();return 0;}
        uintptr_t page=physical_alloc();if(!page){slab_unlock();return 0;}
        idx=empty;slabs[idx]=(struct slab){.page=page,.size=size};
    }
    struct slab *s=&slabs[idx];
    for(unsigned j=0;j<PAGE/size;j++)if(!(s->bits[j/64]&(1ULL<<(j%64)))){
        s->bits[j/64]|=1ULL<<(j%64);s->live++;
        uint8_t *p=(uint8_t *)(s->page+j*size);
        for(unsigned k=0;k<size;k++)p[k]=0;
        slab_unlock();return p;
    }
    slab_unlock();return 0;
}
int slab_free(void *ptr){
    uintptr_t p=(uintptr_t)ptr;
    if(!p)return 0;
    slab_lock();
    for(unsigned i=0;i<SLABS;i++){
        struct slab *s=&slabs[i];
        if(!s->page||p<s->page||p-s->page>=PAGE)continue;
        unsigned off=(unsigned)(p-s->page),j=off/s->size;
        if(off%s->size||!(s->bits[j/64]&(1ULL<<(j%64)))){slab_unlock();return 0;}
        for(unsigned k=0;k<s->size;k++)((uint8_t *)p)[k]=0;
        s->bits[j/64]&=~(1ULL<<(j%64));
        int ok=1;
        if(!--s->live){ok=physical_free(s->page);*s=(struct slab){0};}
        slab_unlock();return ok;
    }
    slab_unlock();return 0;
}
int slab_test(void){
    unsigned before=physical_available(),lo=physical_zone_available(0),hi=physical_zone_available(1);
    if(lo+hi!=before||slab_alloc(0)||slab_alloc(513)||physical_alloc_zone(2))return 0;
    for(unsigned z=0;z<2;z++)if(physical_zone_available(z)){
        uintptr_t p=physical_alloc_zone(z);
        if(!p||zone(p/PAGE)!=z||!physical_free(p))return 0;
    }
    void *p[130];
    for(unsigned i=0;i<130;i++){
        p[i]=slab_alloc(24);if(!p[i]||((uintptr_t)p[i]&31))return 0;
        *(uint8_t *)p[i]=77;
    }
    if(physical_available()!=before-2||slab_free((uint8_t *)p[1]+1)||!slab_free(p[1])||slab_free(p[1]))return 0;
    void *again=slab_alloc(24);if(again!=p[1]||*(uint8_t *)again)return 0;
    p[1]=again;
    for(unsigned i=0;i<130;i++)if(!slab_free(p[i]))return 0;
    for(unsigned n=64;n<=512;n*=2){void *q=slab_alloc(n);if(!q||!slab_free(q))return 0;}
    return physical_available()==before&&physical_zone_available(0)==lo&&physical_zone_available(1)==hi;
}

/* Validate allocator ownership and accounting at quiescent checkpoints. */
int memory_audit(void){
    unsigned counts[2]={0,0};int ok=1;
    slab_lock();lock();
    for(unsigned i=0;i<COUNT;i++){
        int e=bit(eligible,i),u=bit(used,i);
        if(u&&!e)ok=0;
        if(e&&!u)counts[zone(i)]++;
    }
    if(counts[0]!=zone_free[0]||counts[1]!=zone_free[1]||counts[0]+counts[1]!=available)ok=0;
    for(unsigned i=0;i<SLABS;i++){
        struct slab *s=&slabs[i];
        if(!s->page){if(s->size||s->live||s->bits[0]||s->bits[1])ok=0;continue;}
        if(s->page<LOW||s->page>=LIMIT||(s->page&(PAGE-1))||
           !bit(used,s->page/PAGE)||s->size<32||s->size>512||(s->size&(s->size-1))){ok=0;continue;}
        unsigned n=0;
        for(unsigned j=0;j<128;j++)if(s->bits[j/64]&(1ULL<<(j%64))){n++;if(j>=PAGE/s->size)ok=0;}
        if(!n||n!=s->live)ok=0;
        for(unsigned j=0;j<i;j++)if(slabs[j].page==s->page)ok=0;
    }
    unlock();slab_unlock();return ok;
}
