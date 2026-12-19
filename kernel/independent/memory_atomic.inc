/* Experimental general physical-frame allocator.
 * A free bit is the publication/claim token; per-frame state tracks
 * ownership and poison lifecycle. No locks on allocation or release.
 * Audit and memory map initialization require quiescent callers. */
#define ZONE_SPLIT (0x4000000u/PAGE)
enum {FRAME_RESERVED,FRAME_VIRGIN,FRAME_POISON,FRAME_LIVE,FRAME_SLAB,FRAME_RETIRING,FRAME_PINNED};
_Static_assert(__atomic_always_lock_free(1,0),"byte CAS required");
_Static_assert(__atomic_always_lock_free(8,0),"64-bit CAS required");
static uint8_t states[COUNT] __attribute__((aligned(64)));
static uint64_t eligible[WORDS],free_bits[WORDS] __attribute__((aligned(64)));
static unsigned zone_free[2];
static unsigned zone(unsigned i){return i>=ZONE_SPLIT;}
static unsigned zone_start(unsigned z){return z?ZONE_SPLIT/WORD_BITS:LOW/PAGE/WORD_BITS;}
static unsigned zone_end(unsigned z){return z?WORDS:ZONE_SPLIT/WORD_BITS;}
static uint8_t frame_state(unsigned i){return __atomic_load_n(&states[i],__ATOMIC_ACQUIRE);}
static int change_state(unsigned i,uint8_t from,uint8_t to){
    return __atomic_compare_exchange_n(&states[i],&from,to,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE);
}
static unsigned population(uint64_t x){
    x-=((x>>1)&UINT64_C(0x5555555555555555));
    x=(x&UINT64_C(0x3333333333333333))+((x>>2)&UINT64_C(0x3333333333333333));
    x=(x+(x>>4))&UINT64_C(0x0f0f0f0f0f0f0f0f);
    return (unsigned)((x*UINT64_C(0x0101010101010101))>>56);
}
static int address_valid(uintptr_t p){return p>=LOW&&p<LIMIT&&!(p&(PAGE-1));}
static void region(uint64_t base,uint64_t length,int permit){
    if(!length||base>=LIMIT)return;
    uint64_t end=length>LIMIT-base?LIMIT:base+length;
    uint64_t first=permit?(base+PAGE-1)/PAGE:base/PAGE;
    uint64_t last=permit?end/PAGE:(end+PAGE-1)/PAGE;
    for(;first<last;first++){
        uint64_t m=UINT64_C(1)<<(first%WORD_BITS);
        if(permit)eligible[first/WORD_BITS]|=m;else eligible[first/WORD_BITS]&=~m;
    }
}
struct mmap_entry {uint64_t base,length;uint32_t type,reserved;};
int physical_init(uint32_t info){
    const uint8_t *start=(const uint8_t *)(uintptr_t)info;
    uint32_t total=*(const uint32_t *)start;
    const uint32_t *mmap=0;
    for(uint32_t off=8;off<=total-8;){
        const uint32_t *tag=(const uint32_t *)(start+off);
        if(tag[0]==0)break;
        if(tag[0]==3)return 0;
        if(tag[0]==6){if(mmap)return 0;mmap=tag;}
        off+=(tag[1]+7)&~7u;
    }
    if(!mmap||mmap[1]<16||mmap[2]<24||(mmap[2]&7)||mmap[3]||
       (mmap[1]-16)%mmap[2]||mmap[1]==16)return 0;
    for(unsigned w=0;w<WORDS;w++)eligible[w]=0;
    for(int pass=0;pass<2;pass++)
        for(uint32_t off=16;off<mmap[1];off+=mmap[2]){
            const struct mmap_entry *e=(const struct mmap_entry *)((const uint8_t *)mmap+off);
            if((e->type==1)==(pass==0))region(e->base,e->length,pass==0);
        }
    region(0,LOW,0);region(info,total,0);
    zone_free[0]=zone_free[1]=0;
    for(unsigned w=0;w<WORDS;w++){
        free_bits[w]=eligible[w];zone_free[zone(w*WORD_BITS)]+=population(eligible[w]);
        for(unsigned j=0;j<WORD_BITS;j++)
            states[w*WORD_BITS+j]=(eligible[w]&(UINT64_C(1)<<j))?FRAME_VIRGIN:FRAME_RESERVED;
    }
    return zone_free[0]+zone_free[1]>=2;
}
static uintptr_t take_zone(unsigned z,int slab){
    for(unsigned w=zone_start(z);w<zone_end(z);w++){
        uint64_t old=__atomic_load_n(&free_bits[w],__ATOMIC_ACQUIRE);
        while(old){
            unsigned j=(unsigned)__builtin_ctzll(old);
            uint64_t mask=UINT64_C(1)<<j;
            if(!__atomic_compare_exchange_n(&free_bits[w],&old,old&~mask,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))continue;
            unsigned i=w*WORD_BITS+j;
            uintptr_t p=(uintptr_t)i*PAGE;
            uint8_t state=frame_state(i);
            if(!(eligible[w]&mask)||(state!=FRAME_VIRGIN&&state!=FRAME_POISON))memory_corruption(MEM_CORRUPT_METADATA);
            if(!__atomic_fetch_sub(&zone_free[z],1,__ATOMIC_RELAXED))memory_corruption(MEM_CORRUPT_METADATA);
            if(state==FRAME_POISON&&!page_matches(p,PAGE_POISON))memory_corruption(MEM_CORRUPT_PAGE);
            page_fill(p,0);kasan_page_live(p);
            if(!change_state(i,state,slab?FRAME_SLAB:FRAME_LIVE))memory_corruption(MEM_CORRUPT_METADATA);
            return p;
        }
    }
    return 0;
}
static uintptr_t alloc_range(unsigned start,unsigned end,int slab){
    uintptr_t p=start<ZONE_SPLIT?take_zone(0,slab):0;
    return !p&&end>ZONE_SPLIT?take_zone(1,slab):p;
}
/* Reserve a contiguous run for permanent controller metadata. The free
 * bit remains the exclusive claim token. Keep frame states unchanged until
 * the whole run is claimed; a collision republishes only our own prefix.
 * Audits, as elsewhere in this allocator, require quiescent callers. */
static int pin_claim(unsigned i){
    unsigned w=i/WORD_BITS;
    uint64_t mask=UINT64_C(1)<<(i%WORD_BITS);
    uint64_t old=__atomic_load_n(&free_bits[w],__ATOMIC_ACQUIRE);
    while(old&mask){
        if(!__atomic_compare_exchange_n(&free_bits[w],&old,old&~mask,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))continue;
        uint8_t state=frame_state(i);
        if(!(eligible[w]&mask)||(state!=FRAME_VIRGIN&&state!=FRAME_POISON))memory_corruption(MEM_CORRUPT_METADATA);
        if(!__atomic_fetch_sub(&zone_free[zone(i)],1,__ATOMIC_RELAXED))memory_corruption(MEM_CORRUPT_METADATA);
        return 1;
    }
    return 0;
}
static void pin_unclaim(unsigned i){
    unsigned w=i/WORD_BITS;
    uint64_t mask=UINT64_C(1)<<(i%WORD_BITS);
    __atomic_fetch_add(&zone_free[zone(i)],1,__ATOMIC_RELAXED);
    if(__atomic_fetch_or(&free_bits[w],mask,__ATOMIC_RELEASE)&mask)memory_corruption(MEM_CORRUPT_METADATA);
}
uintptr_t physical_pin_run(unsigned pages){
    if(!pages||pages>COUNT-LOW/PAGE)return 0;
    unsigned run=0;
    for(unsigned i=LOW/PAGE;i<COUNT;i++){
        uint64_t bits=__atomic_load_n(&free_bits[i/WORD_BITS],__ATOMIC_ACQUIRE);
        if(!(bits&(UINT64_C(1)<<(i%WORD_BITS)))){run=0;continue;}
        if(++run!=pages)continue;
        unsigned first=i+1-pages,n=0;
        for(;n<pages;n++)if(!pin_claim(first+n))break;
        if(n!=pages){
            i=first+n;
            while(n)pin_unclaim(first+--n);
            run=0;continue;
        }
        for(unsigned j=first;j<=i;j++){
            uintptr_t p=(uintptr_t)j*PAGE;
            uint8_t state=frame_state(j);
            if(state==FRAME_POISON&&!page_matches(p,PAGE_POISON))memory_corruption(MEM_CORRUPT_PAGE);
            page_fill(p,0);kasan_page_live(p);
            if(!change_state(j,state,FRAME_PINNED))memory_corruption(MEM_CORRUPT_METADATA);
        }
        return (uintptr_t)first*PAGE;
    }
    return 0;
}
uintptr_t physical_alloc(void){return alloc_range(LOW/PAGE,COUNT,0);}
uintptr_t physical_alloc_zone(unsigned z){return z<2?take_zone(z,0):0;}
static void publish_free(uintptr_t p){
    unsigned i=p/PAGE,w=i/WORD_BITS;
    uint64_t mask=UINT64_C(1)<<(i%WORD_BITS);
    kasan_page_dead(p);page_fill(p,PAGE_POISON);
    if(!change_state(i,FRAME_RETIRING,FRAME_POISON))memory_corruption(MEM_CORRUPT_METADATA);
    /* Count before publishing the bit; another CPU may immediately claim it. */
    __atomic_fetch_add(&zone_free[zone(i)],1,__ATOMIC_RELAXED);
    if(__atomic_fetch_or(&free_bits[w],mask,__ATOMIC_RELEASE)&mask)memory_corruption(MEM_CORRUPT_METADATA);
}
static int free_page(uintptr_t p,int slab){
    if(!address_valid(p)||!change_state(p/PAGE,slab?FRAME_SLAB:FRAME_LIVE,FRAME_RETIRING))return 0;
    publish_free(p);return 1;
}
int physical_free(uintptr_t p){return free_page(p,0);}
int physical_alloc_batch(uintptr_t *out,unsigned n){
    if(!out||!n||n>8)return 0;
    uintptr_t batch[8];
    unsigned i=0;
    for(;i<n;i++){batch[i]=physical_alloc();if(!batch[i])break;}
    if(i!=n){while(i)if(!physical_free(batch[--i]))memory_corruption(MEM_CORRUPT_METADATA);return 0;}
    for(i=0;i<n;i++)out[i]=batch[i];
    return 1;
}
int physical_free_batch(const uintptr_t *frames,unsigned n){
    if(!frames||!n||n>8)return 0;
    for(unsigned i=0;i<n;i++){
        if(!address_valid(frames[i]))return 0;
        for(unsigned j=0;j<i;j++)if(frames[i]==frames[j])return 0;
    }
    unsigned i=0;
    for(;i<n;i++)if(!change_state(frames[i]/PAGE,FRAME_LIVE,FRAME_RETIRING))break;
    if(i!=n){
        while(i)if(!change_state(frames[--i]/PAGE,FRAME_RETIRING,FRAME_LIVE))memory_corruption(MEM_CORRUPT_METADATA);
        return 0;
    }
    for(i=0;i<n;i++)publish_free(frames[i]);
    return 1;
}
unsigned physical_zone_available(unsigned z){return z<2?__atomic_load_n(&zone_free[z],__ATOMIC_RELAXED):0;}
unsigned physical_available(void){return physical_zone_available(0)+physical_zone_available(1);}
unsigned physical_pressure(void){unsigned n=physical_available();return n<16?2:n<64?1:0;}
unsigned physical_cache_stat(unsigned cpu,unsigned which){(void)cpu;(void)which;return 0;}
void physical_table_pool_init(unsigned cpus){(void)cpus;}
int physical_table_alloc4(uintptr_t *out){return physical_alloc_batch(out,4);}
int physical_table_free_batch(const uintptr_t *p,unsigned n){return n<=5&&physical_free_batch(p,n);}
unsigned physical_table_stat(unsigned cpu,unsigned which){(void)cpu;(void)which;return 0;}
static int atomic_audit(unsigned *owned){
    unsigned count[2]={0,0};*owned=0;
    for(unsigned w=0;w<WORDS;w++){
        uint64_t f=__atomic_load_n(&free_bits[w],__ATOMIC_ACQUIRE);
        if(f&~eligible[w])return 0;
        for(unsigned j=0;j<WORD_BITS;j++){
            uint64_t mask=UINT64_C(1)<<j;
            unsigned state=frame_state(w*WORD_BITS+j);
            if(!(eligible[w]&mask)){if(state!=FRAME_RESERVED)return 0;continue;}
            if(state==FRAME_RESERVED||state==FRAME_RETIRING||state>FRAME_PINNED)return 0;
            if(!!(f&mask)!=(state==FRAME_VIRGIN||state==FRAME_POISON))return 0;
            *owned+=state==FRAME_SLAB;
        }
        count[zone(w*WORD_BITS)]+=population(f);
    }
    return count[0]==physical_zone_available(0)&&count[1]==physical_zone_available(1);
}

