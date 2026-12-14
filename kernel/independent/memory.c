#include "memory.h"
#include "kasan.h"
/* Bootstrap allocator: only RAM in the current first-GiB identity map.
 * Reserved low memory covers the linked kernel, GDT, stack and page tables. */
#define PAGE 4096u
#define LIMIT 0x40000000u
#define LOW 0x1000000u
#define COUNT (LIMIT/PAGE)
static uint8_t eligible[COUNT/8], used[COUNT/8], poisoned[COUNT/8], slab_owned[COUNT/8];
#define PAGE_POISON UINT64_C(0xdead4a11dead4a11)
static void page_fill(uintptr_t addr,uint64_t value){
    volatile uint64_t *p=(volatile uint64_t *)addr;
    for(unsigned j=0;j<PAGE/8;j++)p[j]=value;
}
static int page_matches(uintptr_t addr,uint64_t value){
    const volatile uint64_t *p=(const volatile uint64_t *)addr;
    for(unsigned j=0;j<PAGE/8;j++)if(p[j]!=value)return 0;
    return 1;
}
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
    for(unsigned i=0;i<sizeof eligible;i++){eligible[i]=0;used[i]=0;poisoned[i]=0;slab_owned[i]=0;}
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
static uintptr_t alloc_range(unsigned start,unsigned end,int slab){
    lock();
    for(unsigned i=start;i<end;i++)
        if(bit(eligible,i)&&!bit(used,i)){
            uintptr_t p=(uintptr_t)i*PAGE;
            if(bit(poisoned,i)&&!page_matches(p,PAGE_POISON))memory_corruption(MEM_CORRUPT_PAGE);
            mark(poisoned,i,0);mark(slab_owned,i,slab);mark(used,i,1);available--;zone_free[zone(i)]--;unlock();
            page_fill(p,0);
            kasan_page_live(p);
            return p;
        }
    unlock();return 0;
}
uintptr_t physical_alloc(void){return alloc_range(LOW/PAGE,COUNT,0);}
uintptr_t physical_alloc_zone(unsigned z){
    if(z>1)return 0;
    return alloc_range(z?ZONE_SPLIT:LOW/PAGE,z?COUNT:ZONE_SPLIT,0);
}
unsigned physical_zone_available(unsigned z){
    if(z>1)return 0;
    lock();unsigned n=zone_free[z];unlock();return n;
}
unsigned physical_pressure(void){
    lock();unsigned n=available;unlock();
    return n<16?2:n<64?1:0;
}
static int free_page(uintptr_t addr,int slab) {
    if(addr<LOW||addr>=LIMIT||(addr&(PAGE-1)))return 0;
    unsigned i=(unsigned)(addr/PAGE);
    lock();
    if(!bit(eligible,i)||!bit(used,i)||bit(slab_owned,i)!=slab){unlock();return 0;}
    kasan_page_dead(addr);
    page_fill(addr,PAGE_POISON);
    mark(poisoned,i,1);mark(slab_owned,i,0);mark(used,i,0);available++;zone_free[zone(i)]++;unlock();return 1;
}
int physical_free(uintptr_t addr){return free_page(addr,0);}
unsigned physical_available(void){lock();unsigned n=available;unlock();return n;}

/* Out-of-line metadata, exact-size redzones and freed-slot poisoning.
 * A slot has a 32-byte prefix, a class-sized payload, and a 32-byte
 * suffix; bytes after the requested length are also protected. */
#define SLABS 32u
#define REDZONE 32u
#define SLOTS 64u
#define RED_BYTE 0xa7u
#define FREE_BYTE 0xd3u
struct slab {uintptr_t page;unsigned size,live;uint64_t bits;uint16_t requested[SLOTS];};
static struct slab slabs[SLABS];
static unsigned slab_guard;
static void slab_lock(void){
    while(__atomic_exchange_n(&slab_guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&slab_guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void slab_unlock(void){__atomic_store_n(&slab_guard,0,__ATOMIC_RELEASE);}
static unsigned stride(unsigned size){return size+2*REDZONE;}
static unsigned capacity(unsigned size){return PAGE/stride(size);}
static int size_valid(unsigned size){return size>=32&&size<=512&&!(size&(size-1));}
static uintptr_t slot(const struct slab *s,unsigned j){return s->page+j*stride(s->size);}
static void fill(uintptr_t addr,unsigned n,uint8_t byte){
    volatile uint8_t *p=(volatile uint8_t *)addr;
    for(unsigned j=0;j<n;j++)p[j]=byte;
}
static int matches(uintptr_t addr,unsigned n,uint8_t byte){
    const volatile uint8_t *p=(const volatile uint8_t *)addr;
    for(unsigned j=0;j<n;j++)if(p[j]!=byte)return 0;
    return 1;
}
/* Caller holds slab_lock; validate metadata before using it for indexing. */
static unsigned slab_check(const struct slab *s,int locked){
    if(!s->page){
        if(s->size||s->live||s->bits)return MEM_CORRUPT_METADATA;
        for(unsigned j=0;j<SLOTS;j++)if(s->requested[j])return MEM_CORRUPT_METADATA;
        return 0;
    }
    if(s->page<LOW||s->page>=LIMIT||(s->page&(PAGE-1))||!size_valid(s->size))return MEM_CORRUPT_METADATA;
    if(!locked)lock();
    int owned=bit(eligible,s->page/PAGE)&&bit(used,s->page/PAGE)&&bit(slab_owned,s->page/PAGE);
    if(!locked)unlock();
    if(!owned)return MEM_CORRUPT_METADATA;
    unsigned cap=capacity(s->size),live=0;
    if(s->bits>>cap)return MEM_CORRUPT_METADATA;
    for(unsigned j=0;j<SLOTS;j++){
        unsigned n=s->requested[j];
        if(j>=cap){if(n)return MEM_CORRUPT_METADATA;continue;}
        uintptr_t a=slot(s,j);
        if(s->bits&(UINT64_C(1)<<j)){
            if(!n||n>s->size)return MEM_CORRUPT_METADATA;
            live++;
            if(!matches(a,REDZONE,RED_BYTE)||!matches(a+REDZONE+n,stride(s->size)-REDZONE-n,RED_BYTE))return MEM_CORRUPT_REDZONE;
        }else{
            if(n)return MEM_CORRUPT_METADATA;
            if(!matches(a,stride(s->size),FREE_BYTE))return MEM_CORRUPT_SLAB;
        }
    }
    if(!live||live!=s->live)return MEM_CORRUPT_METADATA;
    return 0;
}
void *slab_alloc(unsigned bytes){
    if(!bytes||bytes>512)return 0;
    unsigned size=32;while(size<bytes)size*=2;
    slab_lock();unsigned idx=SLABS,empty=SLABS;
    for(unsigned i=0;i<SLABS;i++){
        unsigned bad=slab_check(&slabs[i],0);if(bad)memory_corruption(bad);
        if(!slabs[i].page){if(empty==SLABS)empty=i;}
        else if(slabs[i].size==size&&slabs[i].live<capacity(size)){idx=i;break;}
    }
    if(idx==SLABS){
        if(empty==SLABS){slab_unlock();return 0;}
        uintptr_t page=alloc_range(LOW/PAGE,COUNT,1);if(!page){slab_unlock();return 0;}
        idx=empty;slabs[idx]=(struct slab){.page=page,.size=size};
        fill(page,PAGE,FREE_BYTE);
        kasan_slab_page(page,idx);
    }
    struct slab *s=&slabs[idx];
    for(unsigned j=0;j<capacity(size);j++)if(!(s->bits&(UINT64_C(1)<<j))){
        uintptr_t a=slot(s,j);
        s->bits|=UINT64_C(1)<<j;s->live++;s->requested[j]=(uint16_t)bytes;
        fill(a,REDZONE,RED_BYTE);
        fill(a+REDZONE,bytes,0);
        fill(a+REDZONE+bytes,stride(size)-REDZONE-bytes,RED_BYTE);
        kasan_slab_live(idx,j*stride(size)+REDZONE,bytes);
        slab_unlock();return (void *)(a+REDZONE);
    }
    slab_unlock();return 0;
}
int slab_free(void *ptr){
    uintptr_t p=(uintptr_t)ptr;
    if(!p)return 0;
    slab_lock();
    for(unsigned i=0;i<SLABS;i++){
        struct slab *s=&slabs[i];
        unsigned bad=slab_check(s,0);if(bad)memory_corruption(bad);
        if(!s->page||p<s->page||p-s->page>=PAGE)continue;
        unsigned off=(unsigned)(p-s->page);
        if(off<REDZONE){slab_unlock();return 0;}
        off-=REDZONE;
        unsigned j=off/stride(s->size);
        if(off%stride(s->size)||j>=capacity(s->size)||!(s->bits&(UINT64_C(1)<<j))){slab_unlock();return 0;}
        kasan_slab_dead(i,j*stride(s->size),stride(s->size));
        fill(slot(s,j),stride(s->size),FREE_BYTE);
        s->bits&=~(UINT64_C(1)<<j);s->requested[j]=0;
        int ok=1;
        if(!--s->live){ok=free_page(s->page,1);*s=(struct slab){0};}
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
        for(unsigned j=0;j<24;j++)if(((uint8_t *)p[i])[j])return 0;
        *(uint8_t *)p[i]=77;
    }
    if(physical_available()!=before-(130+capacity(32)-1)/capacity(32)||!memory_audit()||physical_free((uintptr_t)p[0]&~(uintptr_t)(PAGE-1))||
       slab_free((uint8_t *)p[1]+1)||!slab_free(p[1])||slab_free(p[1]))return 0;
    if(!matches((uintptr_t)p[1],24,FREE_BYTE))return 0;
    void *again=slab_alloc(24);if(again!=p[1]||*(uint8_t *)again)return 0;
    p[1]=again;
    for(unsigned i=0;i<130;i++)if(!slab_free(p[i]))return 0;
    for(unsigned n=1;n<=512;n*=2){void *q=slab_alloc(n);if(!q||!slab_free(q))return 0;}
    return physical_available()==before&&physical_zone_available(0)==lo&&physical_zone_available(1)==hi;
}

/* Validate metadata and active slab redzones at quiescent checkpoints.
 * Freed physical pages are checked lazily on reuse, not scanned here. */
int memory_audit(void){
    unsigned counts[2]={0,0},owned_count=0,slab_count=0;int ok=1;
    slab_lock();lock();
    for(unsigned i=0;i<COUNT;i++){
        int e=bit(eligible,i),u=bit(used,i),p=bit(poisoned,i);
        int slab=bit(slab_owned,i);
        if((u&&!e)||(p&&(!e||u))||(slab&&(!e||!u)))ok=0;
        if(slab)owned_count++;
        if(e&&!u)counts[zone(i)]++;
    }
    if(counts[0]!=zone_free[0]||counts[1]!=zone_free[1]||counts[0]+counts[1]!=available)ok=0;
    for(unsigned i=0;i<SLABS;i++){
        struct slab *s=&slabs[i];
        if(slab_check(s,1)){ok=0;continue;}
        if(!s->page)continue;
        slab_count++;
        for(unsigned j=0;j<i;j++)if(slabs[j].page==s->page)ok=0;
    }
    if(slab_count!=owned_count)ok=0;
    unlock();slab_unlock();return ok;
}
