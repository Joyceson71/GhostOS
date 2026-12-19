#include "memory.h"
#include "kasan.h"
#include "smp.h"
#include <stddef.h>
/* Bootstrap allocator: only RAM in the current first-GiB identity map.
 * Reserved low memory covers the linked kernel, GDT, stack and page tables. */
#define PAGE 4096u
#define LIMIT 0x40000000u
#define LOW 0x1000000u
#define COUNT (LIMIT/PAGE)
#define WORD_BITS 64u
#define WORDS (COUNT/WORD_BITS)
#ifndef GHOST_ATOMIC_PAGES
static uint64_t eligible[WORDS], used[WORDS], poisoned[WORDS], slab_owned[WORDS], pinned[WORDS];
#ifdef GHOST_TABLE_MAGAZINE
static uint64_t table_owned[WORDS];
#endif
/* First potentially free word in each zone. Freeing a lower frame
 * rewinds the hint, preserving lowest-address allocation order. */
static unsigned first_word[2];
#define PAGE_CACHE_CPUS 8u
#define PAGE_CACHE_DEPTH 8u
/* Non-reserving AP-local frame magazines. Global bitmap remains authoritative;
 * a frame reclaimed by another CPU becomes a harmless stale hint. */
static struct __attribute__((aligned(64))) {uintptr_t frames[PAGE_CACHE_DEPTH];unsigned count,hits,misses;} page_cache[PAGE_CACHE_CPUS];
static unsigned cache_cpu(void){
    if(!smp_ready())return 0;
    unsigned cpu=smp_cpu_index();return cpu<PAGE_CACHE_CPUS?cpu:0;
}
#endif
#define PAGE_POISON UINT64_C(0xdead4a11dead4a11)
static void page_fill(uintptr_t addr,uint64_t value){
    uintptr_t p=addr;size_t n=PAGE/8;
    __asm__ volatile("cld; rep stosq":"+D"(p),"+c"(n):"a"(value):"memory","cc");
}
static int page_matches(uintptr_t addr,uint64_t value){
    uintptr_t p=addr;size_t n=PAGE/8;unsigned char ok;
    __asm__ volatile("cld; repe scasq; sete %0":"=&q"(ok),"+D"(p),"+c"(n):"a"(value):"memory","cc");
    return ok;
}
#ifdef GHOST_ATOMIC_PAGES
#include "memory_atomic.inc"
#else
static unsigned available,allocator_lock,zone_free[2];
#define ZONE_SPLIT (0x4000000u/PAGE)
static unsigned zone(unsigned i){return i<ZONE_SPLIT?0:1;}
static void lock(void){
    while(__atomic_exchange_n(&allocator_lock,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&allocator_lock,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void unlock(void){__atomic_store_n(&allocator_lock,0,__ATOMIC_RELEASE);}
static int bit(const uint64_t *map,unsigned i){return (map[i/WORD_BITS]>>(i%WORD_BITS))&1u;}
static void mark(uint64_t *map,unsigned i,int value){
    uint64_t mask=UINT64_C(1)<<(i%WORD_BITS);
    if(value)map[i/WORD_BITS]|=mask;else map[i/WORD_BITS]&=~mask;
}
/* Portable branchless SWAR count, no optional POPCNT or libgcc. */
static unsigned population(uint64_t x){
    x-=((x>>1)&UINT64_C(0x5555555555555555));
    x=(x&UINT64_C(0x3333333333333333))+((x>>2)&UINT64_C(0x3333333333333333));
    x=(x+(x>>4))&UINT64_C(0x0f0f0f0f0f0f0f0f);
    return (unsigned)((x*UINT64_C(0x0101010101010101))>>56);
}
static unsigned zone_start(unsigned z){return z?ZONE_SPLIT/WORD_BITS:LOW/PAGE/WORD_BITS;}
static unsigned zone_end(unsigned z){return z?WORDS:ZONE_SPLIT/WORD_BITS;}
static uint64_t free_word(unsigned w){return eligible[w]&~used[w];}
static void rewind_hint(unsigned z,unsigned w){if(w<first_word[z])first_word[z]=w;}
static void advance_hint(unsigned z){
    if(first_word[z]<zone_start(z)||first_word[z]>zone_end(z))memory_corruption(MEM_CORRUPT_METADATA);
    while(first_word[z]<zone_end(z)&&!free_word(first_word[z]))first_word[z]++;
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
    for(unsigned i=0;i<WORDS;i++){eligible[i]=0;used[i]=0;poisoned[i]=0;slab_owned[i]=0;pinned[i]=0;}
    for(int pass=0;pass<2;pass++) {
        for(uint32_t off=16;off<mmap[1];off+=mmap[2]){
            const struct mmap_entry *entry=(const struct mmap_entry *)((const uint8_t *)mmap+off);
            if((entry->type==1)==(pass==0))region(entry->base,entry->length,pass==0);
        }
    }
    region(0,LOW,0);
    region(info,total,0);
    available=zone_free[0]=zone_free[1]=0;
    for(unsigned z=0;z<2;z++){
        first_word[z]=zone_start(z);
        for(unsigned w=zone_start(z);w<zone_end(z);w++)zone_free[z]+=population(eligible[w]);
        advance_hint(z);
        available+=zone_free[z];
    }
    return available>=2;
}
static uintptr_t claim_frame_locked(unsigned i,int slab){
    uintptr_t p=(uintptr_t)i*PAGE;
    if(bit(poisoned,i)&&!page_matches(p,PAGE_POISON))memory_corruption(MEM_CORRUPT_PAGE);
    mark(poisoned,i,0);mark(slab_owned,i,slab);mark(used,i,1);
    unsigned z=zone(i);available--;zone_free[z]--;advance_hint(z);
    return p;
}
/* Permanent, contiguous controller storage. No partial claims on failure. */
uintptr_t physical_pin_run(unsigned pages){
    if(!pages||pages>COUNT-LOW/PAGE)return 0;
    unsigned run=0;
    lock();
    for(unsigned i=LOW/PAGE;i<COUNT;i++){
        if(!bit(eligible,i)||bit(used,i)){run=0;continue;}
        if(++run!=pages)continue;
        unsigned first=i+1-pages;
        for(unsigned j=first;j<=i;j++){
            claim_frame_locked(j,0);
            mark(pinned,j,1);
        }
        unlock();
        for(unsigned j=first;j<=i;j++){
            uintptr_t addr=(uintptr_t)j*PAGE;
            page_fill(addr,0);
            kasan_page_live(addr);
        }
        return (uintptr_t)first*PAGE;
    }
    unlock();
    return 0;
}
static uintptr_t alloc_zone_locked(unsigned z,int slab){
    if(!zone_free[z])return 0;
    advance_hint(z);
    unsigned w=first_word[z];
    if(w>=zone_end(z))memory_corruption(MEM_CORRUPT_METADATA);
    return claim_frame_locked(w*WORD_BITS+(unsigned)__builtin_ctzll(free_word(w)),slab);
}
static uintptr_t cache_take(unsigned cpu){
    if(!cpu)return 0;
    if(page_cache[cpu].count>PAGE_CACHE_DEPTH)memory_corruption(MEM_CORRUPT_METADATA);
    while(page_cache[cpu].count){
        uintptr_t p=page_cache[cpu].frames[--page_cache[cpu].count];
        if(p<LOW||p>=LIMIT||(p&(PAGE-1)))memory_corruption(MEM_CORRUPT_METADATA);
        unsigned i=p/PAGE;
        if(bit(eligible,i)&&!bit(used,i)&&(!zone(i)||!zone_free[0])){
            page_cache[cpu].hits++;return claim_frame_locked(i,0);
        }
    }
    page_cache[cpu].misses++;return 0;
}
static uintptr_t alloc_range(unsigned start,unsigned end,int slab){
    lock();
    uintptr_t p=0;
    if(start<ZONE_SPLIT)p=alloc_zone_locked(0,slab);
    if(!p&&end>ZONE_SPLIT)p=alloc_zone_locked(1,slab);
    unlock();
    if(p){page_fill(p,0);kasan_page_live(p);}
    return p;
}
uintptr_t physical_alloc(void){return alloc_range(LOW/PAGE,COUNT,0);}
uintptr_t physical_alloc_zone(unsigned z){
    if(z>1)return 0;
    return alloc_range(z?ZONE_SPLIT:LOW/PAGE,z?COUNT:ZONE_SPLIT,0);
}
/* All-or-nothing small batch: one allocator lock acquisition. Pages
 * remain individually owned and must be released individually. */
int physical_alloc_batch(uintptr_t *out,unsigned n){
    if(!out||!n||n>8)return 0;
    unsigned cpu=cache_cpu();
    lock();
    if(available<n){unlock();return 0;}
    for(unsigned i=0;i<n;i++){
        uintptr_t p=cache_take(cpu);
        if(!p)p=alloc_zone_locked(0,0);
        if(!p)p=alloc_zone_locked(1,0);
        if(!p)memory_corruption(MEM_CORRUPT_METADATA);
        out[i]=p;
    }
    unlock();
    for(unsigned i=0;i<n;i++){page_fill(out[i],0);kasan_page_live(out[i]);}
    return 1;
}
unsigned physical_zone_available(unsigned z){
    if(z>1)return 0;
    lock();unsigned n=zone_free[z];unlock();return n;
}
unsigned physical_pressure(void){
    lock();unsigned n=available;unlock();
    return n<16?2:n<64?1:0;
}
static int free_valid(uintptr_t addr,int slab){
    if(addr<LOW||addr>=LIMIT||(addr&(PAGE-1)))return 0;
    unsigned i=addr/PAGE;
#ifdef GHOST_TABLE_MAGAZINE
    if(bit(table_owned,i))return 0;
#endif
    return !bit(pinned,i)&&bit(eligible,i)&&bit(used,i)&&bit(slab_owned,i)==slab;
}
static void free_locked(uintptr_t addr){
    unsigned i=addr/PAGE;
    kasan_page_dead(addr);page_fill(addr,PAGE_POISON);
    mark(poisoned,i,1);mark(slab_owned,i,0);mark(used,i,0);
    available++;zone_free[zone(i)]++;rewind_hint(zone(i),i/WORD_BITS);
}
static int free_page(uintptr_t addr,int slab){
    lock();if(!free_valid(addr,slab)){unlock();return 0;}
    free_locked(addr);unlock();return 1;
}
int physical_free(uintptr_t addr){return free_page(addr,0);}
int physical_free_batch(const uintptr_t *frames,unsigned n){
    if(!frames||!n||n>8)return 0;
    unsigned cpu=cache_cpu();lock();
    for(unsigned i=0;i<n;i++){
        if(!free_valid(frames[i],0)){unlock();return 0;}
        for(unsigned j=0;j<i;j++)if(frames[j]==frames[i]){unlock();return 0;}
    }
    for(unsigned i=0;i<n;i++){
        free_locked(frames[i]);
        if(cpu&&page_cache[cpu].count<PAGE_CACHE_DEPTH)
            page_cache[cpu].frames[page_cache[cpu].count++]=frames[i];
    }
    unlock();return 1;
}
unsigned physical_cache_stat(unsigned cpu,unsigned which){
    if(cpu>=PAGE_CACHE_CPUS||which>2)return 0;
    lock();unsigned n=which==0?page_cache[cpu].count:which==1?page_cache[cpu].hits:page_cache[cpu].misses;
    unlock();return n;
}
/* Optional bounded page-table-only magazines. Reserved frames are
 * immutable after publication and cannot enter the general allocator.
 * Two bits per slot: FREE=0, LIVE=1, RETIRING=2. A four-frame claim
 * uses one CAS, and retirement precedes poisoning and publication. */
#ifdef GHOST_TABLE_MAGAZINE
#define TABLE_SLOTS 8u
#define TABLE_FREE 0u
#define TABLE_LIVE 1u
#define TABLE_RETIRING 2u
static struct __attribute__((aligned(64))) {
    uintptr_t frame[TABLE_SLOTS];
    unsigned state,hits,misses;
} table_pool[PAGE_CACHE_CPUS];
static unsigned pool_cpus;
static unsigned slot_state(unsigned state,unsigned i){return (state>>(2*i))&3u;}
static int table_take(unsigned cpu,uintptr_t *out){
    unsigned old=__atomic_load_n(&table_pool[cpu].state,__ATOMIC_ACQUIRE);
    for(;;){
        unsigned next=old,n=0;
        for(unsigned i=0;i<TABLE_SLOTS&&n<4;i++)
            if(slot_state(old,i)==TABLE_FREE){
                out[n++]=table_pool[cpu].frame[i];next|=TABLE_LIVE<<(2*i);
            }
        if(n!=4){
            __atomic_fetch_add(&table_pool[cpu].misses,1,__ATOMIC_RELAXED);return 0;
        }
        if(__atomic_compare_exchange_n(&table_pool[cpu].state,&old,next,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))break;
    }
    for(unsigned i=0;i<4;i++){
        if(!page_matches(out[i],PAGE_POISON))memory_corruption(MEM_CORRUPT_PAGE);
        page_fill(out[i],0);kasan_page_live(out[i]);
    }
    __atomic_fetch_add(&table_pool[cpu].hits,1,__ATOMIC_RELAXED);return 1;
}
static unsigned table_find(uintptr_t p,unsigned *slot){
    unsigned n=__atomic_load_n(&pool_cpus,__ATOMIC_ACQUIRE);
    for(unsigned cpu=1;cpu<n;cpu++)
        for(unsigned i=0;i<TABLE_SLOTS;i++)if(table_pool[cpu].frame[i]==p){*slot=i;return cpu;}
    return 0;
}
static int table_transition(unsigned cpu,unsigned mask,unsigned from,unsigned to){
    unsigned old=__atomic_load_n(&table_pool[cpu].state,__ATOMIC_ACQUIRE);
    for(;;){
        unsigned next=old;
        for(unsigned i=0;i<TABLE_SLOTS;i++)if(mask&(1u<<i)){
            if(slot_state(old,i)!=from)return 0;
            next=(next&~(3u<<(2*i)))|(to<<(2*i));
        }
        if(__atomic_compare_exchange_n(&table_pool[cpu].state,&old,next,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return 1;
    }
}
#endif
void physical_table_pool_init(unsigned cpus){
#ifdef GHOST_TABLE_MAGAZINE
    if(cpus<2||cpus>PAGE_CACHE_CPUS||__atomic_load_n(&pool_cpus,__ATOMIC_ACQUIRE))return;
    lock();
    /* Preserve the DMA zone and leave at least 64 ordinary normal frames.
     * This bounded reserve is deliberately not pressure-reclaimable. */
    if(zone_free[1]<(cpus-1)*TABLE_SLOTS+64){unlock();return;}
    for(unsigned cpu=1;cpu<cpus;cpu++)
        for(unsigned i=0;i<TABLE_SLOTS;i++){
            uintptr_t p=alloc_zone_locked(1,0);
            if(!p)memory_corruption(MEM_CORRUPT_METADATA);
            mark(table_owned,p/PAGE,1);page_fill(p,PAGE_POISON);kasan_page_dead(p);
            table_pool[cpu].frame[i]=p;
        }
    __atomic_store_n(&pool_cpus,cpus,__ATOMIC_RELEASE);
    unlock();
    /* Before any AP workload, exercise exhaustion and cross-allocator
     * rejection on CPU 1's magazine. */
    uintptr_t a[4],b[4],extra[4];
    if(!table_take(1,a)||!table_take(1,b)||table_take(1,extra)||physical_free(a[0])||
       physical_free_batch(a,4)||!physical_table_free_batch(a,4)||physical_table_free_batch(a,4)||
       !physical_table_free_batch(b,4)||!memory_audit())memory_corruption(MEM_CORRUPT_METADATA);
#else
    (void)cpus;
#endif
}
int physical_table_alloc4(uintptr_t *out){
    if(!out)return 0;
#ifdef GHOST_TABLE_MAGAZINE
    unsigned cpu=cache_cpu();
    if(cpu&&cpu<__atomic_load_n(&pool_cpus,__ATOMIC_ACQUIRE)&&table_take(cpu,out))return 1;
#endif
    return physical_alloc_batch(out,4);
}
int physical_table_free_batch(const uintptr_t *frames,unsigned n){
    if(!frames||!n||n>5)return 0;
#ifdef GHOST_TABLE_MAGAZINE
    uintptr_t ordinary[5];unsigned count=0,cpu=0,mask=0;
    for(unsigned i=0;i<n;i++){
        if(!frames[i])return 0;
        for(unsigned j=0;j<i;j++)if(frames[i]==frames[j])return 0;
        unsigned slot=0,c=table_find(frames[i],&slot);
        if(!c){ordinary[count++]=frames[i];continue;}
        if(cpu&&cpu!=c)return 0;
        cpu=c;mask|=1u<<slot;
    }
    if(!cpu)return physical_free_batch(frames,n);
    if(population(mask)!=4)return 0;
    unsigned state=__atomic_load_n(&table_pool[cpu].state,__ATOMIC_ACQUIRE);
    for(unsigned i=0;i<TABLE_SLOTS;i++)if((mask&(1u<<i))&&slot_state(state,i)!=TABLE_LIVE)return 0;
    /* A page-table owner is exclusive until destroy returns. Mixed
     * releases have at most one ordinary extra table. */
    if(count&&!physical_free_batch(ordinary,count))return 0;
    if(!table_transition(cpu,mask,TABLE_LIVE,TABLE_RETIRING))memory_corruption(MEM_CORRUPT_METADATA);
    for(unsigned i=0;i<TABLE_SLOTS;i++)if(mask&(1u<<i)){
        uintptr_t p=table_pool[cpu].frame[i];kasan_page_dead(p);page_fill(p,PAGE_POISON);
    }
    if(!table_transition(cpu,mask,TABLE_RETIRING,TABLE_FREE))memory_corruption(MEM_CORRUPT_METADATA);
    return 1;
#else
    return physical_free_batch(frames,n);
#endif
}
unsigned physical_table_stat(unsigned cpu,unsigned which){
#ifdef GHOST_TABLE_MAGAZINE
    if(!cpu||cpu>=__atomic_load_n(&pool_cpus,__ATOMIC_ACQUIRE))return 0;
    if(which==0)return TABLE_SLOTS;
    if(which==1)return __atomic_load_n(&table_pool[cpu].hits,__ATOMIC_RELAXED);
    if(which==2)return __atomic_load_n(&table_pool[cpu].misses,__ATOMIC_RELAXED);
    if(which==3){
        unsigned state=__atomic_load_n(&table_pool[cpu].state,__ATOMIC_ACQUIRE),n=0;
        for(unsigned i=0;i<TABLE_SLOTS;i++)n+=slot_state(state,i)==TABLE_FREE;
        return n;
    }
#else
    (void)cpu;(void)which;
#endif
    return 0;
}
unsigned physical_available(void){lock();unsigned n=available;unlock();return n;}

#endif
unsigned physical_atomic_mode(void){
#ifdef GHOST_ATOMIC_PAGES
    return 1;
#else
    return 0;
#endif
}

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
    uintptr_t p=addr;size_t count=n;
    __asm__ volatile("cld; rep stosb":"+D"(p),"+c"(count):"a"(byte):"memory","cc");
}
static int matches(uintptr_t addr,unsigned n,uint8_t byte){
    uintptr_t p=addr;size_t count=n/8;unsigned char ok;
    uint64_t pattern=UINT64_C(0x0101010101010101)*byte;
    if(count){
        __asm__ volatile("cld; repe scasq; sete %0":"=&q"(ok),"+D"(p),"+c"(count):"a"(pattern):"memory","cc");
        if(!ok)return 0;
    }
    count=n%8;
    if(!count)return 1;
    __asm__ volatile("cld; repe scasb; sete %0":"=&q"(ok),"+D"(p),"+c"(count):"a"(byte):"memory","cc");
    return ok;
}
/* Caller holds slab_lock; validate metadata before using it for indexing. */
static unsigned slab_check(const struct slab *s,int locked){
    if(!s->page){
        if(s->size||s->live||s->bits)return MEM_CORRUPT_METADATA;
        for(unsigned j=0;j<SLOTS;j++)if(s->requested[j])return MEM_CORRUPT_METADATA;
        return 0;
    }
    if(s->page<LOW||s->page>=LIMIT||(s->page&(PAGE-1))||!size_valid(s->size))return MEM_CORRUPT_METADATA;
#ifdef GHOST_ATOMIC_PAGES
    (void)locked;
    int owned=frame_state(s->page/PAGE)==FRAME_SLAB;
#else
    if(!locked)lock();
    int owned=bit(eligible,s->page/PAGE)&&bit(used,s->page/PAGE)&&bit(slab_owned,s->page/PAGE);
    if(!locked)unlock();
#endif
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
    uintptr_t batch[4];
    if(!physical_alloc_batch(batch,4))return 0;
    uintptr_t invalid[2]={batch[0],batch[0]};
    if(physical_free_batch(invalid,2)||physical_available()!=before-4)return 0;
    invalid[1]=0;
    if(physical_free_batch(invalid,2)||physical_available()!=before-4)return 0;
    if(!physical_free_batch(batch,4)||physical_free_batch(batch,4)||physical_available()!=before)return 0;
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
    slab_lock();
#ifdef GHOST_ATOMIC_PAGES
    if(!atomic_audit(&owned_count))ok=0;
    (void)counts;
#else
    lock();
    for(unsigned cpu=0;cpu<PAGE_CACHE_CPUS;cpu++){
        unsigned n=page_cache[cpu].count;
        if(n>PAGE_CACHE_DEPTH){ok=0;continue;}
        for(unsigned i=0;i<n;i++){
            uintptr_t a=page_cache[cpu].frames[i];
            if(a<LOW||a>=LIMIT||(a&(PAGE-1))||!bit(eligible,a/PAGE))ok=0;
        }
    }
#ifdef GHOST_TABLE_MAGAZINE
    unsigned pool_count=0,pool_bits=0,n=__atomic_load_n(&pool_cpus,__ATOMIC_ACQUIRE);
    if(n>PAGE_CACHE_CPUS)ok=0;
    else for(unsigned cpu=1;cpu<n;cpu++){
        unsigned state=__atomic_load_n(&table_pool[cpu].state,__ATOMIC_ACQUIRE);
        for(unsigned i=0;i<TABLE_SLOTS;i++){
            uintptr_t p=table_pool[cpu].frame[i];
            if(p<LOW||p>=LIMIT||(p&(PAGE-1))||!bit(table_owned,p/PAGE)||slot_state(state,i)==3)ok=0;
            pool_count++;
        }
    }
#endif
    unsigned expected[2]={zone_end(0),zone_end(1)};
    for(unsigned w=0;w<WORDS;w++){
        uint64_t e=eligible[w],u=used[w],p=poisoned[w],slab=slab_owned[w];
        uint64_t pin=pinned[w];
        if((u&~e)||(p&(~e|u))||(slab&(~e|~u))||(pin&(~e|~u|slab|p)))ok=0;
#ifdef GHOST_TABLE_MAGAZINE
        uint64_t t=table_owned[w];
        if(t&(~e|~u|slab|p|pin))ok=0;
        pool_bits+=population(t);
#endif
        unsigned z=zone(w*WORD_BITS);
        uint64_t free=e&~u;
        if(w<zone_start(z)&&e)ok=0;
        if(free&&expected[z]==zone_end(z))expected[z]=w;
        counts[z]+=population(free);owned_count+=population(slab);
    }
#ifdef GHOST_TABLE_MAGAZINE
    if(pool_count!=pool_bits)ok=0;
#endif
    if(first_word[0]!=expected[0]||first_word[1]!=expected[1])ok=0;
    if(counts[0]!=zone_free[0]||counts[1]!=zone_free[1]||counts[0]+counts[1]!=available)ok=0;
#endif
    for(unsigned i=0;i<SLABS;i++){
        struct slab *s=&slabs[i];
        if(slab_check(s,1)){ok=0;continue;}
        if(!s->page)continue;
        slab_count++;
        for(unsigned j=0;j<i;j++)if(slabs[j].page==s->page)ok=0;
    }
    if(slab_count!=owned_count)ok=0;
#ifndef GHOST_ATOMIC_PAGES
    unlock();
#endif
    slab_unlock();return ok;
}


#ifdef GHOST_HW_LAB
/* Three-page permanent reservation in a disposable guest. Check counters
 * and both release paths before any hardware tables use this allocator. */
int physical_pin_test(void){
    unsigned before=physical_available();
    if(physical_pin_run(0)||physical_pin_run(UINT32_MAX)||physical_available()!=before)return 0;
    uintptr_t base=physical_pin_run(3);
    if(!base||(base&(PAGE-1))||physical_available()!=before-3)return 0;
    for(unsigned i=0;i<3;i++){
        uintptr_t p=base+i*PAGE;
        if(!page_matches(p,0)||physical_free(p))return 0;
    }
    uintptr_t ordinary=physical_alloc();
    if(!ordinary||(ordinary>=base&&ordinary<base+3*PAGE)||physical_available()!=before-4)return 0;
    uintptr_t mixed[2]={ordinary,base+PAGE};
    if(physical_free_batch(mixed,2)||physical_available()!=before-4||!physical_free(ordinary))return 0;
    return physical_available()==before-3&&memory_audit();
}
#endif
