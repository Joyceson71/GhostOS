#include "memory.h"
/* Bootstrap allocator: only RAM in the current first-GiB identity map.
 * Reserved low memory covers the linked kernel, GDT, stack and page tables. */
#define PAGE 4096u
#define LIMIT 0x40000000u
#define LOW 0x1000000u
#define COUNT (LIMIT/PAGE)
static uint8_t eligible[COUNT/8], used[COUNT/8];
static unsigned available,allocator_lock;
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
    available=0;
    for(unsigned i=0;i<COUNT;i++)if(bit(eligible,i))available++;
    return available>=2;
}
uintptr_t physical_alloc(void) {
    lock();
    for(unsigned i=LOW/PAGE;i<COUNT;i++)
        if(bit(eligible,i)&&!bit(used,i)){
            mark(used,i,1);available--;unlock();
            volatile uint8_t *p=(volatile uint8_t *)(uintptr_t)(i*PAGE);
            for(unsigned j=0;j<PAGE;j++)p[j]=0;
            return (uintptr_t)p;
        }
    unlock();return 0;
}
int physical_free(uintptr_t addr) {
    if(addr<LOW||addr>=LIMIT||(addr&(PAGE-1)))return 0;
    unsigned i=(unsigned)(addr/PAGE);
    lock();
    if(!bit(eligible,i)||!bit(used,i)){unlock();return 0;}
    mark(used,i,0);available++;unlock();return 1;
}
unsigned physical_available(void){lock();unsigned n=available;unlock();return n;}
