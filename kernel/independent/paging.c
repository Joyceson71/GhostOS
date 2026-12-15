#include "paging.h"
#include "memory.h"
#include "layout.h"

#define PAGE 4096ULL
#define PRESENT 1ULL
#define WRITE 2ULL
#define HUGE 128ULL
#define NX (1ULL<<63)
#define FRAME_MASK 0x000ffffffffff000ULL
#define ZERO_COW 0x200ULL
#define CACHED_RX 0x400ULL
#define REF_PAGE 0x800ULL
#define HEAP_SLOT 16u
#define MAP_SLOT 48u
static const uint8_t zero_page[4096] __attribute__((aligned(4096),used))={0};
#define LOW_TABLES 8
#define ENTRIES 512
static uint64_t pml4[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pdpt[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pt[LOW_TABLES][ENTRIES] __attribute__((aligned(4096)));
static uint64_t high_pdpt[ENTRIES] __attribute__((aligned(4096)));
static uint64_t high_pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t high_pt[LOW_TABLES][ENTRIES] __attribute__((aligned(4096)));
extern char __text_start[],__text_end[],__ro_start[],__ro_end[],__image_end[];

int paging_protect(void) {
    uint32_t a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"0"(0x80000001u),"2"(0));
    if(!(d&(1u<<20)))return 0; /* Require hardware NX support. */
    uintptr_t ts=kernel_phys(__text_start),te=kernel_phys(__text_end);
    uintptr_t rs=kernel_phys(__ro_start),re=kernel_phys(__ro_end);
    uintptr_t end=kernel_phys(__image_end);
    if((ts|te|rs|re)&(PAGE-1)||ts<0x100000||ts>=te||te>rs||rs>=re||
       re>end||end>LOW_TABLES*ENTRIES*PAGE)return 0;
    pml4[0]=kernel_phys(pdpt)|PRESENT|WRITE;
    pdpt[0]=kernel_phys(pd)|PRESENT|WRITE;
    pml4[511]=kernel_phys(high_pdpt)|PRESENT|WRITE;
    high_pdpt[510]=kernel_phys(high_pd)|PRESENT|WRITE;
    for(unsigned i=0;i<ENTRIES;i++){
        if(i>=LOW_TABLES){
            pd[i]=(uint64_t)i*ENTRIES*PAGE|PRESENT|WRITE|HUGE|NX;
            continue;
        }
        pd[i]=kernel_phys(pt[i])|PRESENT|WRITE;
        high_pd[((kernel_virtual_base-KERNEL_BASE)>>21)+i]=kernel_phys(high_pt[i])|PRESENT|WRITE;
        for(unsigned j=0;j<ENTRIES;j++){
            uintptr_t addr=((uintptr_t)i*ENTRIES+j)*PAGE;
            if(!addr){pt[i][j]=0;continue;}
            uint64_t flags=PRESENT|WRITE|NX;
            if(addr>=ts&&addr<te)flags=PRESENT;
            else if((addr>=rs&&addr<re)||(addr>=0x100000&&addr<ts))flags=PRESENT|NX;
            /* No executable or writable low alias of linked kernel pages. */
            high_pt[i][j]=(addr>=ts&&addr<end)?addr|flags:0;
            pt[i][j]=addr|((addr>=0x100000&&addr<end)?PRESENT|NX:flags);
        }
    }
    uint32_t lo,hi;
    __asm__ volatile("rdmsr":"=a"(lo),"=d"(hi):"c"(0xc0000080u));
    lo|=1u<<11;
    __asm__ volatile("wrmsr"::"a"(lo),"d"(hi),"c"(0xc0000080u):"memory");
    uintptr_t cr0,cr3;
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    cr0|=1ULL<<16;
    __asm__ volatile("mov %0,%%cr0"::"r"(cr0):"memory");
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    __asm__ volatile("mov %%cr3,%0":"=r"(cr3));
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("rdmsr":"=a"(lo),"=d"(hi):"c"(0xc0000080u));
    return cr3==kernel_phys(pml4)&&(cr0&(1ULL<<16))&&(lo&(1u<<11));
}


/* Inspect the actual installed mapping, ignoring hardware A/D bits. */
int paging_layout_audit(void){
    uintptr_t ts=kernel_phys(__text_start),te=kernel_phys(__text_end);
    uintptr_t rs=kernel_phys(__ro_start),re=kernel_phys(__ro_end),end=kernel_phys(__image_end);
    unsigned slot=(unsigned)((kernel_virtual_base-KERNEL_BASE)>>21);
    const uint64_t mask=FRAME_MASK|PRESENT|WRITE|4|NX;
    for(unsigned i=0;i<ENTRIES;i++){
        uint64_t want=(i>=slot&&i<slot+LOW_TABLES)?kernel_phys(high_pt[i-slot])|PRESENT|WRITE:0;
        if((high_pd[i]&mask)!=want)return 0;
    }
    for(uintptr_t a=0x100000;a<end;a+=PAGE){
        unsigned i=a/(ENTRIES*PAGE),j=(a/PAGE)%ENTRIES;
        uint64_t want=0;
        if(a>=ts&&a<te)want=a|PRESENT;
        else if(a>=rs&&a<re)want=a|PRESENT|NX;
        else if(a>=ts)want=a|PRESENT|WRITE|NX;
        if((pt[i][j]&mask)!=(a|PRESENT|NX)||(high_pt[i][j]&mask)!=want)return 0;
    }
    return (pml4[511]&mask)==(kernel_phys(high_pdpt)|PRESENT|WRITE)&&
           (high_pdpt[510]&mask)==(kernel_phys(high_pd)|PRESENT|WRITE);
}

/* Bootstrap-only changes to the shared supervisor kernel tables.
 * Called before AP startup. Stack guards and IDT are dedicated pages. */
static int protect_kernel(uintptr_t addr,int guard){
    if((addr&(PAGE-1))||addr<(uintptr_t)__ro_end||addr>=(uintptr_t)__image_end)return 0;
    uintptr_t phys=addr-kernel_virtual_base;
    unsigned i=phys/(ENTRIES*PAGE),j=(phys/PAGE)%ENTRIES;
    uint64_t e=high_pt[i][j];
    if((e&(PRESENT|WRITE|NX))!=(PRESENT|WRITE|NX)||e&4)return 0;
    high_pt[i][j]=guard?0:e&~WRITE;
    if(guard)pt[i][j]=0;
    __asm__ volatile("invlpg (%0)"::"r"(addr):"memory");return 1;
}
int paging_kernel_guard(uintptr_t a){return protect_kernel(a,1);}
int paging_kernel_readonly(uintptr_t a){return protect_kernel(a,0);}
/* Every resident process owns four physical page table pages. */
static uintptr_t raw_cr3(void){
    uintptr_t active;__asm__ volatile("mov %%cr3,%0":"=r"(active));return active;
}
static uintptr_t read_cr3(void){return raw_cr3()&FRAME_MASK;}
unsigned paging_pcid_enabled(void){
    uintptr_t cr4;__asm__ volatile("mov %%cr4,%0":"=r"(cr4));
    return (cr4>>17)&1u;
}
/* Experimental: PCID 0 is the kernel root only; PCID 1 is flushed
 * on every user entry, including shared threads and migrated processes.
 * Kernel mapping updates already reload the active kernel root or
 * invalidate the current address on each participating CPU.
 * No global PTEs or per-process retained translations are introduced. */
static void user_root(uintptr_t root){
#ifdef GHOST_EXPERIMENTAL_PCID
    if(paging_pcid_enabled())root|=1;
#endif
    __asm__ volatile("mov %0,%%cr3"::"r"(root):"memory");
}
static void kernel_root(void){
    uintptr_t root=kernel_phys(pml4);
#ifdef GHOST_EXPERIMENTAL_PCID
    if(paging_pcid_enabled())root|=UINT64_C(1)<<63;
#endif
    __asm__ volatile("mov %0,%%cr3"::"r"(root):"memory");
}
/* Enable CPU-local supervisor protections only if CPUID advertises them.
 * User copies use checked supervisor aliases; AC is never opened. */
unsigned paging_cpu_features(void){
    uintptr_t cr4;__asm__ volatile("mov %%cr4,%0":"=r"(cr4));
    uintptr_t flags;__asm__ volatile("pushfq; pop %0":"=r"(flags));
    return (unsigned)((cr4>>20)&3)|((flags&(1ULL<<18))?4u:0u);
}
unsigned paging_cpu_harden(void){
    unsigned a,b,c,d,mask=0;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0),"c"(0));
    if(a>=7){
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(7),"c"(0));
        if(b&(1u<<7))mask|=1;
        if(b&(1u<<20))mask|=2;
    }
    uintptr_t cr4;
    __asm__ volatile("pushfq; andq $-262145,(%%rsp); popfq; mov %%cr4,%0":"=r"(cr4)::"cc","memory");
    cr4=(cr4&~(3ULL<<20))|((uint64_t)mask<<20);
#ifdef GHOST_EXPERIMENTAL_PCID
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if((c&(1u<<17))&&raw_cr3()==kernel_phys(pml4))cr4|=1ULL<<17;
#endif
    __asm__ volatile("mov %0,%%cr4"::"r"(cr4):"memory");
    return paging_cpu_features();
}
/* Walk only the active, bounded 4 MiB native userspace aperture.
 * All ancestors must permit user access. No arbitrary physical address
 * supplied by a process is dereferenced. Page tables are kernel-owned.
 * The scheduler guarantees stable mappings throughout a copy. */
static uintptr_t user_alias_root(uintptr_t frame,uintptr_t addr,int write){
    if(addr<0x40000000ULL||addr>=0x40400000ULL)return 0;
    if(frame<0x1000000||frame>=0x40000000||(frame&4095))return 0;
    unsigned shift=39;
    for(unsigned level=0;level<4;level++,shift-=9){
        uint64_t e=((const uint64_t *)frame)[(addr>>shift)&511];
        if((e&(PRESENT|4))!=(PRESENT|4)||(write&&!(e&WRITE))||(level<3&&(e&HUGE)))return 0;
        frame=e&FRAME_MASK;
        if(frame>=0x40000000||(!frame))return 0;
        if(frame<0x1000000&&(level<3||write||frame!=kernel_phys(zero_page)))return 0;
    }
    return frame+(addr&4095);
}
static uintptr_t user_alias(uintptr_t addr,int write){return user_alias_root(read_cr3(),addr,write);}
static int copy_range(uintptr_t root,uintptr_t a,uint64_t n,int write){
    if(!n)return 1;
    if(a<0x40000000ULL||a>=0x40400000ULL||n>0x40400000ULL-a)return 0;
    for(uint64_t i=0;i<n;){
        if(!user_alias_root(root,a+i,write))return 0;
        uint64_t step=4096-((a+i)&4095);
        i+=step<n-i?step:n-i;
    }
    return 1;
}
int paging_copy_from(void *dst,uintptr_t src,uint64_t n){
    uintptr_t root=read_cr3();
    if(!copy_range(root,src,n,0))return 0;
    for(uint64_t i=0;i<n;){
        uintptr_t p=user_alias_root(root,src+i,0);if(!p)return 0;
        uint64_t step=4096-(p&4095);if(step>n-i)step=n-i;
        for(uint64_t j=0;j<step;j++)((uint8_t *)dst)[i+j]=((volatile const uint8_t *)p)[j];
        i+=step;
    }
    return 1;
}
int paging_copy_to(uintptr_t dst,const void *src,uint64_t n){
    uintptr_t root=read_cr3();
    if(!copy_range(root,dst,n,1))return 0;
    for(uint64_t i=0;i<n;){
        uintptr_t p=user_alias_root(root,dst+i,1);if(!p)return 0;
        uint64_t step=4096-(p&4095);if(step>n-i)step=n-i;
        for(uint64_t j=0;j<step;j++)((volatile uint8_t *)p)[j]=((const uint8_t *)src)[i+j];
        i+=step;
    }
    return 1;
}
int paging_user_zero(uintptr_t dst,uint64_t n){
    uintptr_t root=read_cr3();
    if(!copy_range(root,dst,n,1))return 0;
    for(uint64_t i=0;i<n;){
        uintptr_t p=user_alias_root(root,dst+i,1);if(!p)return 0;
        uint64_t step=4096-(p&4095);if(step>n-i)step=n-i;
        for(uint64_t j=0;j<step;j++)((volatile uint8_t *)p)[j]=0;
        i+=step;
    }
    return 1;
}
int paging_user_atomic32(uintptr_t a,uint32_t *out){
    if(a&3)return 0;
    uintptr_t p=user_alias(a,0);if(!p)return 0;
    *out=__atomic_load_n((uint32_t *)p,__ATOMIC_ACQUIRE);return 1;
}
static int claim(struct user_space *s,unsigned mode){
    unsigned idle=0;
    return __atomic_compare_exchange_n(&s->busy,&idle,mode,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED);
}
static void release(struct user_space *s){__atomic_store_n(&s->busy,0,__ATOMIC_RELEASE);}
/* Content-addressed immutable library pages. The cache holds no
 * reference of its own: last unmap immediately returns the frame. */
#define RX_CACHE_MAX 64u
struct rx_page {uintptr_t frame;unsigned refs;};
static struct rx_page rx_cache[RX_CACHE_MAX];
static unsigned cache_guard,cache_hits,cache_live,cache_refs;
static void cache_lock(void){
    while(__atomic_exchange_n(&cache_guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&cache_guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void cache_unlock(void){__atomic_store_n(&cache_guard,0,__ATOMIC_RELEASE);}
static uintptr_t cache_get(const uint8_t *bytes,unsigned n){
    cache_lock();unsigned empty=RX_CACHE_MAX;
    for(unsigned i=0;i<RX_CACHE_MAX;i++){
        struct rx_page *p=&rx_cache[i];
        if(!p->refs){if(empty==RX_CACHE_MAX)empty=i;continue;}
        const uint8_t *frame=(const uint8_t *)p->frame;unsigned j=0;
        for(;j<PAGE;j++)if(frame[j]!=(j<n?bytes[j]:0))break;
        if(j==PAGE){p->refs++;cache_refs++;cache_hits++;uintptr_t f=p->frame;cache_unlock();return f;}
    }
    if(empty==RX_CACHE_MAX){cache_unlock();return 0;}
    uintptr_t frame=physical_alloc();
    if(frame){
        for(unsigned i=0;i<n;i++)((uint8_t *)frame)[i]=bytes[i];
        rx_cache[empty]=(struct rx_page){frame,1};cache_live++;cache_refs++;
    }
    cache_unlock();return frame;
}
static int cache_put(uintptr_t frame){
    cache_lock();
    for(unsigned i=0;i<RX_CACHE_MAX;i++)if(rx_cache[i].refs&&rx_cache[i].frame==frame){
        cache_refs--;int ok=1;
        if(!--rx_cache[i].refs){rx_cache[i].frame=0;cache_live--;ok=physical_free(frame);}
        cache_unlock();return ok;
    }
    cache_unlock();return 0;
}
/* Reference-counted mutable frames. All operations are serialized by
 * cache_guard; no frame may be freed while a PTE holds a reference. */
#define REF_MAX 512u
static struct rx_page refs[REF_MAX];
static unsigned ref_count;
static int ref_add(uintptr_t frame,unsigned initial){
    cache_lock();unsigned empty=REF_MAX;
    for(unsigned i=0;i<REF_MAX;i++){
        if(refs[i].refs&&refs[i].frame==frame){refs[i].refs++;ref_count++;cache_unlock();return 1;}
        if(!refs[i].refs&&empty==REF_MAX)empty=i;
    }
    if(!initial||empty==REF_MAX){cache_unlock();return 0;}
    refs[empty]=(struct rx_page){frame,initial};ref_count+=initial;cache_unlock();return 1;
}
static int ref_put(uintptr_t frame){
    cache_lock();
    for(unsigned i=0;i<REF_MAX;i++)if(refs[i].refs&&refs[i].frame==frame){
        ref_count--;int ok=1;
        if(!--refs[i].refs){refs[i].frame=0;ok=physical_free(frame);}
        cache_unlock();return ok;
    }
    cache_unlock();return 0;
}
unsigned paging_ref_stat(void){cache_lock();unsigned n=ref_count;cache_unlock();return n;}
static int cache_retain(uintptr_t frame){
    cache_lock();
    for(unsigned i=0;i<RX_CACHE_MAX;i++)if(rx_cache[i].refs&&rx_cache[i].frame==frame){
        rx_cache[i].refs++;cache_refs++;cache_hits++;cache_unlock();return 1;
    }
    cache_unlock();return 0;
}
static int image_drop(uint64_t e){
    if(e&CACHED_RX)return cache_put(e&FRAME_MASK);
    if(!(e&PRESENT))return 1;
    if(e&REF_PAGE)return ref_put(e&FRAME_MASK);
    if(e&ZERO_COW)return 1;
    return physical_free(e&FRAME_MASK);
}
unsigned paging_cache_stat(unsigned which){
    cache_lock();unsigned v=which==0?cache_live:which==1?cache_refs:cache_hits;cache_unlock();return v;
}
#define USER_BASE 0x40000000ULL
#define USER_END 0x40400000ULL
static uint64_t *pte(struct user_space *s,unsigned i){
    if(i<ENTRIES)return s->l1?&((uint64_t *)s->l1)[i]:0;
    return i<2*ENTRIES&&s->l1_extra?&((uint64_t *)s->l1_extra)[i-ENTRIES]:0;
}
static unsigned slot_of(uintptr_t a){return (unsigned)((a-USER_BASE)/PAGE);}
uintptr_t paging_heap_base(const struct user_space *s){return s->heap_base?s->heap_base:VM_HEAP_BASE;}
uintptr_t paging_stack_top(const struct user_space *s){return s->stack_top?s->stack_top:0x40003000ULL;}
static unsigned heap_slot(const struct user_space *s){return slot_of(paging_heap_base(s));}
static unsigned random_slot(unsigned n){
    unsigned a,b,c,d;__asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(c&(1u<<30))for(unsigned i=0;i<10;i++){
        unsigned r;unsigned char ok;
        __asm__ volatile("rdrand %0; setc %1":"=r"(r),"=qm"(ok)::"cc");
        if(ok)return r%n;
    }
    return 0;
}
static int destroy_claimed(struct user_space *s){
    uintptr_t pages[]={s->root,s->l3,s->l2,s->l1,s->l1_extra};
    int ok=1;
    if(s->l1){
        uint64_t *l1=(uint64_t *)s->l1;
        for(unsigned i=8;i<ENTRIES;i++){
            uint64_t e=l1[i];
            if(!image_drop(e))ok=0;
            l1[i]=0;
        }
    }
    if(s->l1_extra)for(unsigned i=512;i<1024;i++){
        uint64_t *e=pte(s,i);
        if(!s->stack_top||i!=slot_of(s->stack_top-PAGE))if(!image_drop(*e))ok=0;
        *e=0;
    }
    unsigned count=0;
    for(unsigned i=0;i<5;i++)if(pages[i]){
        volatile uint64_t *p=(volatile uint64_t *)pages[i];
        for(unsigned j=0;j<ENTRIES;j++)p[j]=0;
        pages[count++]=pages[i];
    }
    if(count&&!physical_table_free_batch(pages,count))ok=0;
    s->root=s->l3=s->l2=s->l1=s->l1_extra=0;s->heap_base=s->stack_top=s->stack_low=0;s->heap_pages=0;s->regions=s->readonly=s->shared=s->noaccess=0;release(s);return ok;
}
int paging_space_destroy(struct user_space *s){
    if(!claim(s,2))return 0;
    if(s->root&&read_cr3()==s->root){release(s);return 0;}
    return destroy_claimed(s);
}
static int valid_frame(uintptr_t frame) {
    return frame>=0x1000000&&frame<0x40000000&&!(frame&(PAGE-1));
}
int paging_space_create(struct user_space *s,uintptr_t code,uintptr_t stack,uintptr_t data) {
    if(read_cr3()!=kernel_phys(pml4)||
       (code&&!valid_frame(code))||!valid_frame(stack)||code==stack||
       (data&&(!valid_frame(data)||data==code||data==stack))||!claim(s,2))return 0;
    if(s->root||s->l3||s->l2||s->l1){release(s);return 0;}
    uintptr_t frames[4];
    if(!physical_table_alloc4(frames)){release(s);return 0;}
    s->root=frames[0];s->l3=frames[1];s->l2=frames[2];s->l1=frames[3];
    uint64_t *l4=(uint64_t *)s->root,*l3=(uint64_t *)s->l3,
             *l2=(uint64_t *)s->l2,*l1=(uint64_t *)s->l1;
    l4[0]=s->l3|PRESENT|WRITE|4;
    l4[511]=pml4[511]; /* shared supervisor-only kernel mapping */
    l3[0]=kernel_phys(pd)|PRESENT|WRITE;
    l3[2]=pdpt[2]; /* supervisor-only framebuffer window */
    l3[1]=s->l2|PRESENT|WRITE|4;
    l2[0]=s->l1|PRESENT|WRITE|4;
    if(code)l1[0]=code|PRESENT|4;
    l1[2]=stack|PRESENT|WRITE|4|NX;
    if(data)l1[4]=data|PRESENT|WRITE|4|NX;
    release(s);return 1;
}
static int layout_at(struct user_space *s,uintptr_t stack,uintptr_t heap,uintptr_t top){
    if(!claim(s,2))return 0;
    if(!valid_frame(s->l1)||s->l1_extra){release(s);return 0;}
    uintptr_t extra=physical_alloc();
    if(!extra){release(s);return 0;}
    s->l1_extra=extra;((uint64_t *)s->l2)[1]=extra|PRESENT|WRITE|4;
    ((uint64_t *)s->l1)[2]=0;
    s->heap_base=heap;s->stack_top=top;s->stack_low=top-PAGE;
    *pte(s,slot_of(top-PAGE))=stack|PRESENT|WRITE|4|NX;
    release(s);return 1;
}
int paging_pie_layout(struct user_space *s,uintptr_t stack){
    return layout_at(s,stack,0x40300000ULL+random_slot(6)*0x20000ULL,
                     0x403c0000ULL+random_slot(8)*0x8000ULL+0x7000ULL);
}
int paging_space_enter(struct user_space *s){
    if(read_cr3()!=kernel_phys(pml4)||!claim(s,1))return 0;
    if(!valid_frame(s->root)){release(s);return 0;}
    user_root(s->root);return 1;
}
int paging_user_leave(struct user_space *s){
    if(__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE)!=1||read_cr3()!=s->root)return 0;
    kernel_root();
    release(s);return 1;
}
/* A process address space is exclusive to one CPU. Inactive mutations
 * cannot race entry or destruction; CR3 reload flushes non-global entries. */
int paging_space_shared(struct user_space *s,uintptr_t frame){
    if(read_cr3()!=kernel_phys(pml4)||(frame&&!valid_frame(frame))||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;
    if(frame?l1[6]!=0:l1[6]==0){release(s);return 0;}
    l1[6]=frame?(frame|PRESENT|WRITE|4|NX):0;
    release(s);return 1;
}

#define FB_VIRTUAL 0x80000000ULL
#define FB_TABLES 4u
static uint64_t fb_pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t fb_pt[FB_TABLES][ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_framebuffer(uint64_t phys,uint64_t bytes){
    unsigned a,b,c,d,bits=36;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000000u),"c"(0));
    if(a>=0x80000008u){
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000008u),"c"(0));
        bits=a&255;
    }
    if(bits<32||bits>52)return 0;
    uint64_t limit=UINT64_C(1)<<bits;
    if(read_cr3()!=kernel_phys(pml4)||pdpt[2]||phys<0x40000000ULL||
       phys>=limit||!bytes||bytes>limit-phys)return 0;
    uint64_t offset=phys&(PAGE-1),base=phys-offset;
    if(bytes+offset>FB_TABLES*ENTRIES*PAGE)return 0;
    unsigned pages=(unsigned)((bytes+offset+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++){
        unsigned t=i/ENTRIES;
        fb_pd[t]=kernel_phys(fb_pt[t])|PRESENT|WRITE;
        fb_pt[t][i%ENTRIES]=(base+i*PAGE)|PRESENT|WRITE|NX|0x18;
    }
    pdpt[2]=kernel_phys(fb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return FB_VIRTUAL+offset;
}

#define USB_VIRTUAL 0xc0000000ULL
static uint64_t usb_pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t usb_pt[ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_usb_mmio(uint64_t phys,uint64_t bytes){
    if(read_cr3()!=kernel_phys(pml4)||usb_pd[0]||phys<0x40000000ULL||
       phys>=0x1000000000000ULL||(phys&(PAGE-1))||!bytes||bytes>0x200000||
       bytes>0x1000000000000ULL-phys)return 0;
    unsigned pages=(unsigned)((bytes+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++)usb_pt[i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[0]=kernel_phys(usb_pt)|PRESENT|WRITE;
    pdpt[3]=kernel_phys(usb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return USB_VIRTUAL;
}

/* Independent audio aperture within the existing supervisor-only MMIO region. */
static uint64_t hda_pt[ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_hda_mmio(uint64_t phys,uint64_t bytes){
    if(read_cr3()!=kernel_phys(pml4)||usb_pd[1]||phys<0x40000000ULL||
       phys>=0x1000000000000ULL||(phys&(PAGE-1))||!bytes||bytes>0x200000||
       bytes>0x1000000000000ULL-phys)return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=kernel_phys(usb_pd))return 0;
    unsigned pages=(unsigned)((bytes+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++)hda_pt[i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[1]=kernel_phys(hda_pt)|PRESENT|WRITE;
    pdpt[3]=kernel_phys(usb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return 0xc0200000ULL;
}

static uint64_t storage_pt[2][ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_storage_mmio(unsigned which,uint64_t phys,uint64_t bytes){
    if(which>=2||read_cr3()!=kernel_phys(pml4)||usb_pd[2+which]||
       phys<0x40000000ULL||phys>=0x1000000000000ULL||
       (phys&(PAGE-1))||!bytes||bytes>0x200000||bytes>0x1000000000000ULL-phys)return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=kernel_phys(usb_pd))return 0;
    for(unsigned i=0;i<(bytes+PAGE-1)/PAGE;i++)storage_pt[which][i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[2+which]=kernel_phys(storage_pt[which])|PRESENT|WRITE;
    pdpt[3]=kernel_phys(usb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return 0xc0400000ULL+which*0x200000ULL;
}

static uint64_t apic_pt[2][ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_apic_mmio(unsigned which,uint64_t phys){
    if(which>=2||read_cr3()!=kernel_phys(pml4)||usb_pd[4+which]||
       phys<0x40000000ULL||phys>=0x100000000ULL||(phys&(PAGE-1)))return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=kernel_phys(usb_pd))return 0;
    apic_pt[which][0]=phys|PRESENT|WRITE|NX|0x18;
    usb_pd[4+which]=kernel_phys(apic_pt[which])|PRESENT|WRITE;
    pdpt[3]=kernel_phys(usb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return 0xc0800000ULL+which*0x200000ULL;
}

/* Reserved conventional RAM used only by the AP real-mode trampoline.
 * Never make the page writable and executable simultaneously. */
uintptr_t paging_smp_root(void){return kernel_phys(pml4);}
int paging_smp_trampoline(unsigned executable){
    if(read_cr3()!=kernel_phys(pml4))return 0;
    pt[0][8]=0x8000|PRESENT|(executable?0:WRITE|NX);
    __asm__ volatile("invlpg (%0)"::"r"((uintptr_t)0x8000):"memory");
    return 1;
}

/* Only the isolated AP scheduler needs the supervisor LAPIC aperture
 * during Ring 3 execution. No user permission is set on the PDPT entry. */
int paging_mp_space(struct user_space *s){
    if(read_cr3()!=kernel_phys(pml4)||!pdpt[3]||!claim(s,2))return 0;
    if(!valid_frame(s->l3)){release(s);return 0;}
    ((uint64_t *)s->l3)[3]=pdpt[3]&~4ULL;
    release(s);return 1;
}

/* Single supervisor-only shared test aperture. BSP serializes updates;
 * caller must complete remote invalidation before freeing either frame. */
static uint64_t probe_pt[ENTRIES] __attribute__((aligned(4096)));
void paging_invalidate(uintptr_t addr){__asm__ volatile("invlpg (%0)"::"r"(addr):"memory");}
int paging_probe_map(uintptr_t frame){
    if(read_cr3()!=kernel_phys(pml4)||!pdpt[3]||(frame&&!valid_frame(frame)))return 0;
    usb_pd[6]=kernel_phys(probe_pt)|PRESENT|WRITE;
    __atomic_store_n(&probe_pt[0],frame?frame|PRESENT|WRITE|NX:0,__ATOMIC_RELEASE);
    paging_invalidate(0xc0c00000ULL);return 1;
}

/* AP processes own their address space exclusively for a dispatch.
 * All live PTE mutations execute with IF clear on that owner.
 * No other CPU may enter it; CR3 reload flushes stale non-global entries
 * before migration, and INVLPG invalidates the local active mapping. */
static int vm_owner(struct user_space *s){
    return s&&s->root&&read_cr3()==s->root&&__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE)==1;
}
static int reserved_slot(struct user_space *s,unsigned slot){
    unsigned h=heap_slot(s);
    if(slot>=h&&slot<h+VM_HEAP_MAX)return slot-h<s->heap_pages;
    if(slot>=MAP_SLOT&&slot<MAP_SLOT+VM_MAP_MAX)return (s->regions>>(slot-MAP_SLOT))&1;
    return 0;
}
static int drop_slot(struct user_space *s,unsigned slot){
    uint64_t *p=pte(s,slot);if(!p)return 0;uint64_t e=*p;
    *p=0;
    paging_invalidate(0x40000000ULL+(uint64_t)slot*PAGE);
    return image_drop(e);
}
uint64_t paging_vm_heap(struct user_space *s,uint64_t pages){
    if(!vm_owner(s))return (uint64_t)-13;
    if(pages==UINT64_MAX)return paging_heap_base(s)+(uint64_t)s->heap_pages*PAGE;
    if(pages>VM_HEAP_MAX)return (uint64_t)-22;
    /* UINT64_MAX queries; zero releases the entire heap. */
    {
        for(unsigned i=(unsigned)pages;i<s->heap_pages;i++)if(!drop_slot(s,heap_slot(s)+i))return (uint64_t)-5;
        s->heap_pages=(unsigned)pages;
    }
    return paging_heap_base(s)+(uint64_t)s->heap_pages*PAGE;
}
uint64_t paging_vm_map(struct user_space *s,uint64_t pages,uint64_t flags){
    if(!vm_owner(s))return (uint64_t)-13;
    if(!pages||pages>VM_MAP_MAX||flags!=3)return (uint64_t)-22;
    uint64_t mask=(1ULL<<pages)-1;
    for(unsigned i=0;i+pages<=VM_MAP_MAX;i++){
        uint64_t bits=mask<<i;
        if(!(s->regions&bits)){s->regions|=bits;return VM_MAP_BASE+(uint64_t)i*PAGE;}
    }
    return (uint64_t)-12;
}
int paging_vm_unmap(struct user_space *s,uint64_t addr,uint64_t pages){
    if(!vm_owner(s))return -13;
    if(!pages||pages>VM_MAP_MAX||addr<VM_MAP_BASE||addr>=VM_MAP_BASE+VM_MAP_MAX*PAGE||(addr&(PAGE-1)))return -22;
    unsigned i=(unsigned)((addr-VM_MAP_BASE)/PAGE);
    if(pages>VM_MAP_MAX-i)return -22;
    uint64_t mask=((1ULL<<pages)-1)<<i;
    if((s->regions&mask)!=mask)return -22;
    for(unsigned j=i;j<i+pages;j++)if(!drop_slot(s,MAP_SLOT+j))return -5;
    s->regions&=~mask;s->readonly&=~mask;s->shared&=~mask;s->noaccess&=~mask;return 0;
}
static int slot_readonly(struct user_space *s,unsigned slot){
    return slot>=MAP_SLOT&&slot<MAP_SLOT+VM_MAP_MAX&&((s->readonly>>(slot-MAP_SLOT))&1);
}
int paging_vm_fault(struct user_space *s,uintptr_t addr,uint64_t error){
    if(!vm_owner(s)||(error&~7ULL)||!(error&4)||addr<VM_HEAP_BASE||addr>=USER_END)return 0;
    unsigned slot=(unsigned)((addr-0x40000000ULL)/PAGE);
    uint64_t *p=pte(s,slot);if(!p)return 0;uint64_t e=*p;
    if(slot>=MAP_SLOT&&slot<MAP_SLOT+VM_MAP_MAX&&((s->noaccess>>(slot-MAP_SLOT))&1))return 0;
    if((error&2)&&slot_readonly(s,slot))return 0;
    if(!(error&1)){
        if(!reserved_slot(s,slot))return 0;
        if(e&CACHED_RX){
            if(error&2){
                uintptr_t frame=physical_alloc();if(!frame)return 0;
                const uint8_t *src=(const uint8_t *)(uintptr_t)(e&FRAME_MASK);
                for(unsigned i=0;i<PAGE;i++)((uint8_t *)frame)[i]=src[i];
                *p=frame|PRESENT|WRITE|4|NX;
                if(!cache_put(e&FRAME_MASK))return 0;
            }else *p=e|PRESENT|4|NX|ZERO_COW;
            s->demand_faults++;paging_invalidate(addr);return 1;
        }
        if(e)return 0;
        if(error&2){
            uintptr_t frame=physical_alloc();if(!frame)return 0;
            *p=frame|PRESENT|WRITE|4|NX;
        }else *p=kernel_phys(zero_page)|PRESENT|4|NX|ZERO_COW;
        s->demand_faults++;
    }else{
        if(!(error&2)||!(e&ZERO_COW)||!(e&NX))return 0;
        uintptr_t frame=physical_alloc();if(!frame)return 0;
        if(e&(REF_PAGE|CACHED_RX)){
            const uint8_t *from=(const uint8_t *)(uintptr_t)(e&FRAME_MASK);
            for(unsigned i=0;i<PAGE;i++)((uint8_t *)frame)[i]=from[i];
        }else if((e&FRAME_MASK)!=kernel_phys(zero_page)){physical_free(frame);return 0;}
        *p=frame|PRESENT|WRITE|4|NX;
        paging_invalidate(addr);
        if((e&REF_PAGE)&&!ref_put(e&FRAME_MASK))return 0;
        if((e&CACHED_RX)&&!cache_put(e&FRAME_MASK))return 0;
        s->cow_faults++;
    }
    paging_invalidate(addr);return 1;
}
int paging_vm_access(struct user_space *s,uintptr_t addr,uint64_t len,int write){
    if(!vm_owner(s)||!len||addr<VM_HEAP_BASE||addr>=USER_END||len>USER_END-addr)return 0;
    unsigned first=slot_of(addr),last=slot_of(addr+len-1);
    for(unsigned i=first;i<=last;i++){
        uint64_t *e=pte(s,i);
        if(!e||!reserved_slot(s,i)||!(*e&PRESENT)||!(*e&4)||(write&&!(*e&WRITE)))return 0;
    }
    return 1;
}
int paging_stack_fault(struct user_space *s,uintptr_t addr,uint64_t err,uintptr_t rsp){
    if(!vm_owner(s)||!s->stack_top||err!=6||addr>=s->stack_low||addr<s->stack_low-PAGE||
       s->stack_low<=s->stack_top-4*PAGE||rsp<addr||rsp-addr>128)return 0;
    uint64_t *e=pte(s,slot_of(s->stack_low-PAGE));if(!e||*e)return 0;
    uintptr_t frame=physical_alloc();if(!frame)return 0;
    s->stack_low-=PAGE;*e=frame|PRESENT|WRITE|4|NX;paging_invalidate(addr);return 1;
}
int paging_vm_test(void){
    unsigned before=physical_available();
    uintptr_t c=physical_alloc(),st=physical_alloc();
    struct user_space s={0};
    if(!c||!st||!paging_space_create(&s,c,st,0)||!paging_space_enter(&s))return 0;
    if(paging_vm_heap(&s,33)!=(uint64_t)-22||paging_vm_heap(&s,2)!=VM_HEAP_BASE+2*PAGE||
       paging_vm_map(&s,32,3)!=VM_MAP_BASE||paging_vm_map(&s,1,3)!=(uint64_t)-12||
       !paging_vm_fault(&s,VM_HEAP_BASE,4)||!paging_vm_fault(&s,VM_HEAP_BASE,7)||
       !paging_vm_access(&s,VM_HEAP_BASE,1,1)||paging_vm_fault(&s,VM_HEAP_BASE+2*PAGE,6)||
       paging_vm_fault(&s,VM_MAP_BASE,20)||paging_vm_unmap(&s,VM_MAP_BASE+1,1)!=-22||
       paging_vm_unmap(&s,VM_MAP_BASE,32)||paging_vm_unmap(&s,VM_MAP_BASE,1)!=-22||
       paging_vm_heap(&s,1)!=VM_HEAP_BASE+PAGE||s.demand_faults!=1||s.cow_faults!=1)return 0;
    if(!paging_user_leave(&s)||!paging_thread_stack(&s,1)||!paging_thread_stack(&s,2)||
       paging_thread_stack(&s,1)||paging_thread_stack(&s,0)||paging_thread_stack(&s,4)||
       !paging_thread_enter(&s))return 0;
    if(paging_space_destroy(&s)||paging_space_enter(&s)||paging_thread_stack(&s,3)||
       paging_vm_map(&s,1,3)!=(uint64_t)-13||paging_vm_fault(&s,VM_HEAP_BASE,4)||
       !paging_thread_access(&s,0x40008000ULL,8)||paging_thread_access(&s,0x40009000ULL,8))return 0;
    return paging_thread_leave(&s)&&s.thread_peak==1&&paging_space_destroy(&s)&&physical_free(c)&&physical_free(st)&&physical_available()==before;
}

/* Thread groups share a fixed address space. The busy count (>= 3)
 * excludes all page-table edits until every executor has left. Dynamic
 * VM syscalls/faults intentionally require busy == 1 and are unavailable
 * to these groups. Stacks are prepared before the group is published. */
int paging_thread_stack(struct user_space *s,unsigned index){
    if(index<1||index>3||read_cr3()!=kernel_phys(pml4)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;
    unsigned slot=6+2*index;
    if(l1[slot]){release(s);return 0;}
    uintptr_t frame=physical_alloc();
    if(frame)l1[slot]=frame|PRESENT|WRITE|4|NX;
    release(s);return frame!=0;
}
int paging_thread_enter(struct user_space *s){
    if(read_cr3()!=kernel_phys(pml4))return 0;
    unsigned n=__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE);
    for(;;){
        if(n==1||n==2||n>=6)return 0;
        unsigned next=n?n+1:3;
        if(__atomic_compare_exchange_n(&s->busy,&n,next,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)){
            unsigned peak=__atomic_load_n(&s->thread_peak,__ATOMIC_RELAXED),users=next-2;
            while(peak<users&&!__atomic_compare_exchange_n(&s->thread_peak,&peak,users,0,__ATOMIC_RELAXED,__ATOMIC_RELAXED)){}
            break;
        }
    }
    if(!valid_frame(s->root)){
        unsigned n=__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE);
        while(!__atomic_compare_exchange_n(&s->busy,&n,n==3?0:n-1,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)){}
        return 0;
    }
    user_root(s->root);return 1;
}
int paging_thread_leave(struct user_space *s){
    unsigned n=__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE);
    if(n<3||read_cr3()!=s->root)return 0;
    kernel_root();
    while(!__atomic_compare_exchange_n(&s->busy,&n,n==3?0:n-1,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)){}
    return 1;
}
int paging_thread_access(struct user_space *s,uintptr_t addr,uint64_t len){
    if(read_cr3()!=s->root||__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE)<3||!len||
       addr<0x40008000ULL||addr>=0x4000d000ULL)return 0;
    unsigned slot=(unsigned)((addr-0x40000000ULL)/PAGE);
    return !(slot&1)&&len<=PAGE-(addr&(PAGE-1))&&(((uint64_t *)s->l1)[slot]&PRESENT);
}

/* Extended image region is disjoint from the original stack/heap/mmap ABI. */
int paging_image_map(struct user_space *s,uintptr_t addr,const uint8_t *bytes,uint64_t file,uint64_t mem,int write){
    if(read_cr3()!=kernel_phys(pml4)||addr<0x40080000ULL||addr>=USER_END||(addr&(PAGE-1))||
       !mem||mem>32768||file>mem||mem>USER_END-addr||(file&&!bytes)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    unsigned slot=(addr-0x40000000ULL)/PAGE,n=(mem+PAGE-1)/PAGE;
    for(unsigned i=0;i<n;i++)if(!pte(s,slot+i)||*pte(s,slot+i)){release(s);return 0;}
    for(unsigned i=0;i<n;i++){
        uint64_t off=i*PAGE;
        unsigned nbytes=off<file?(unsigned)(file-off>PAGE?PAGE:file-off):0;
        int cached=!write&&addr>=0x400a0000ULL;
        uintptr_t frame=cached?cache_get(nbytes?bytes+off:0,nbytes):physical_alloc();
        if(!frame){
            for(unsigned j=0;j<i;j++){uint64_t *p=pte(s,slot+j),e=*p;*p=0;if(!image_drop(e)){release(s);return 0;}}
            release(s);return 0;
        }
        if(!cached)for(unsigned j=0;j<nbytes;j++)((uint8_t *)frame)[j]=bytes[off+j];
        *pte(s,slot+i)=frame|PRESENT|4|(write?WRITE|NX:0)|(cached?CACHED_RX:0);
    }
    release(s);return 1;
}
int paging_image_access(const struct user_space *s,uintptr_t addr,uint64_t len,int write){
    if(!s->root||read_cr3()!=s->root||!len||addr<0x40080000ULL||addr>=USER_END||len>USER_END-addr)return 0;
    for(unsigned i=(addr-0x40000000ULL)/PAGE;i<=(addr+len-1-0x40000000ULL)/PAGE;i++)
        if(!pte((struct user_space *)s,i)||!(*pte((struct user_space *)s,i)&PRESENT)||!(*pte((struct user_space *)s,i)&4)||(write&&!(*pte((struct user_space *)s,i)&WRITE)))return 0;
    return 1;
}
int paging_image_reloc(struct user_space *s,uintptr_t addr,uint64_t value){
    if(read_cr3()!=kernel_phys(pml4)||addr<0x40080000ULL||addr>=USER_END||(addr&7)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *p=pte(s,slot_of(addr));uint64_t e=p?*p:0;
    if((e&(PRESENT|WRITE|NX|4))!=(PRESENT|WRITE|NX|4)){release(s);return 0;}
    *(uint64_t *)(uintptr_t)((e&FRAME_MASK)+(addr&(PAGE-1)))=value;
    release(s);return 1;
}

/* Only the inactive, exclusively owned process can roll back library maps.
 * The executable, heap and stack regions are untouched. */
int paging_library_clear(struct user_space *s){
    if(read_cr3()!=kernel_phys(pml4)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;int ok=1;
    for(unsigned i=160;i<ENTRIES;i++){
        uint64_t e=l1[i];l1[i]=0;if(!image_drop(e))ok=0;
    }
    release(s);return ok;
}

/* Only anonymous/private-file mapping reservations may change protection.
 * No executable permissions are granted, and COW remains read-only until
 * a user write fault has produced a private frame. */
int paging_vm_protect(struct user_space *s,uint64_t addr,uint64_t pages,uint64_t prot){
    if(!vm_owner(s))return -13;
    if(!pages||pages>VM_MAP_MAX||(prot!=0&&prot!=1&&prot!=3)||addr<VM_MAP_BASE||
       addr>=VM_MAP_BASE+VM_MAP_MAX*PAGE||(addr&(PAGE-1)))return -22;
    unsigned start=(addr-VM_MAP_BASE)/PAGE;
    if(pages>VM_MAP_MAX-start)return -22;
    uint64_t mask=((1ULL<<pages)-1)<<start;
    if((s->regions&mask)!=mask)return -22;
    if(prot!=3)s->readonly|=mask;else s->readonly&=~mask;
    if(!prot)s->noaccess|=mask;else s->noaccess&=~mask;
    uint64_t *l1=(uint64_t *)s->l1;
    for(unsigned i=start;i<start+pages;i++){
        uint64_t e=l1[MAP_SLOT+i];
        if(e&PRESENT){
            if(prot!=3)e&=~WRITE;else if(!(e&ZERO_COW))e|=WRITE;
            if(!prot)e&=~4ULL;else e|=4;
            l1[MAP_SLOT+i]=e;paging_invalidate(VM_MAP_BASE+i*PAGE);
        }
    }
    return 0;
}
uint64_t paging_vm_file(struct user_space *s,const uint8_t *bytes,unsigned len){
    if(!len||len>16384)return (uint64_t)-22;
    unsigned pages=(len+PAGE-1)/PAGE;
    uint64_t addr=paging_vm_map(s,pages,3);
    if((int64_t)addr<0)return addr;
    uint64_t *l1=(uint64_t *)s->l1;unsigned slot=(addr-0x40000000ULL)/PAGE;
    for(unsigned i=0;i<pages;i++){
        uintptr_t frame=physical_alloc();
        if(!frame){paging_vm_unmap(s,addr,pages);return (uint64_t)-12;}
        unsigned off=i*PAGE;
        for(unsigned j=0;j<PAGE&&off+j<len;j++)((uint8_t *)frame)[j]=bytes[off+j];
        l1[slot+i]=frame|PRESENT|WRITE|4|NX;
    }
    return addr;
}
uint64_t paging_vm_file_lazy(struct user_space *s,const uint8_t *bytes,unsigned len){
    if(!len||len>16384)return (uint64_t)-22;
    unsigned pages=(len+PAGE-1)/PAGE;
    uint64_t addr=paging_vm_map(s,pages,3);
    if((int64_t)addr<0)return addr;
    unsigned slot=slot_of(addr);
    for(unsigned i=0;i<pages;i++){
        unsigned off=i*PAGE,n=len-off>PAGE?PAGE:len-off;
        uintptr_t frame=cache_get(bytes+off,n);
        if(!frame){paging_vm_unmap(s,addr,pages);return (uint64_t)-12;}
        *pte(s,slot+i)=frame|CACHED_RX|NX;
    }
    return addr;
}
uint64_t paging_vm_shared(struct user_space *s,uint64_t pages){
    uint64_t addr=paging_vm_map(s,pages,3);
    if((int64_t)addr<0)return addr;
    uint64_t *l1=(uint64_t *)s->l1;unsigned slot=(addr-0x40000000ULL)/PAGE;
    for(unsigned i=0;i<pages;i++){
        uintptr_t frame=physical_alloc();
        if(!frame){paging_vm_unmap(s,addr,pages);return (uint64_t)-12;}
        if(!ref_add(frame,1)){physical_free(frame);paging_vm_unmap(s,addr,pages);return (uint64_t)-12;}
        l1[slot+i]=frame|PRESENT|WRITE|4|NX|REF_PAGE;
    }
    s->shared|=((1ULL<<pages)-1)<<(slot-MAP_SLOT);return addr;
}
/* Called on kernel CR3 after the parent leaves Ring 3. Both address
 * spaces are inactive. Parent mappings that were converted to COW may
 * remain COW on allocation failure; their contents and permissions stay
 * semantically unchanged. */
int paging_space_clone(struct user_space *dst,struct user_space *src,uintptr_t code,uintptr_t stack,uintptr_t data){
    if(read_cr3()!=kernel_phys(pml4)||!claim(src,2))return 0;
    if(!valid_frame(src->l1)||!paging_space_create(dst,code,stack,data)){release(src);return 0;}
    if(src->l1_extra&&!layout_at(dst,stack,src->heap_base,src->stack_top)){release(src);return 0;}
    if(!claim(dst,2)){release(src);return 0;}
    dst->stack_low=src->stack_low;
    dst->heap_pages=src->heap_pages;dst->regions=src->regions;dst->readonly=src->readonly;dst->shared=src->shared;dst->noaccess=src->noaccess;
    int ok=1;
    for(unsigned i=8;i<(src->l1_extra?1024:512);i++){
        if(src->stack_top&&i==slot_of(src->stack_top-PAGE))continue;
        uint64_t *a=pte(src,i),*b=pte(dst,i),e=*a;if(!(e&PRESENT)&&!(e&CACHED_RX))continue;
        uintptr_t frame=e&FRAME_MASK;
        int shared=i>=MAP_SLOT&&i<MAP_SLOT+VM_MAP_MAX&&((src->shared>>(i-MAP_SLOT))&1);
        if(e&CACHED_RX){if(!cache_retain(frame)){ok=0;break;}}
        else if((e&ZERO_COW)&&!(e&REF_PAGE)){}
        else{
            if(e&REF_PAGE){if(!ref_add(frame,0)){ok=0;break;}}
            else{if(!ref_add(frame,2)){ok=0;break;}e|=REF_PAGE;}
            if(!shared&&(e&NX))e=(e&~WRITE)|ZERO_COW;
            *a=e;
        }
        *b=e;
    }
    release(dst);release(src);return ok;
}

/* Batch-local, UID-scoped named anonymous objects. The name owns one
 * reference per frame; mappings own their own independent references. */
#define NAMED_MAX 8u
struct named_memory {char name[32];unsigned uid,pages;uintptr_t frame[4];};
static struct named_memory *named[NAMED_MAX];
static unsigned named_guard;
static void named_lock(void){
    while(__atomic_exchange_n(&named_guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&named_guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void named_unlock(void){__atomic_store_n(&named_guard,0,__ATOMIC_RELEASE);}
static int named_equal(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int named_drop(unsigned i){
    struct named_memory *n=named[i];int ok=1;
    if(!n)return 1;
    for(unsigned j=0;j<n->pages;j++)if(!ref_put(n->frame[j]))ok=0;
    named[i]=0;return slab_free(n)&&ok;
}
int paging_named_end(void){
    named_lock();int ok=1;
    for(unsigned i=0;i<NAMED_MAX;i++)if(!named_drop(i))ok=0;
    named_unlock();return ok;
}
uint64_t paging_named_map(struct user_space *s,const char *name,unsigned uid,uint64_t pages){
    if(!vm_owner(s)||pages>4)return (uint64_t)-22;
    named_lock();unsigned i=0,empty=NAMED_MAX;
    for(;i<NAMED_MAX;i++){
        if(!named[i]){if(empty==NAMED_MAX)empty=i;continue;}
        if(named_equal(name,named[i]->name))break;
    }
    if(i<NAMED_MAX){
        if(named[i]->uid!=uid){named_unlock();return (uint64_t)-13;}
        if(pages){named_unlock();return (uint64_t)-17;}
    }else{
        if(!pages){named_unlock();return (uint64_t)-2;}
        if(empty==NAMED_MAX){named_unlock();return (uint64_t)-28;}
        i=empty;struct named_memory *n=slab_alloc(sizeof *n);
        if(!n){named_unlock();return (uint64_t)-12;}
        named[i]=n;n->uid=uid;
        for(unsigned j=0;name[j];j++)n->name[j]=name[j];
        for(unsigned j=0;j<pages;j++){
            uintptr_t f=physical_alloc();
            if(!f||!ref_add(f,1)){
                if(f)physical_free(f);
                named_drop(i);named_unlock();return (uint64_t)-12;
            }
            n->frame[n->pages++]=f;
        }
    }
    struct named_memory *n=named[i];
    unsigned count=n->pages;uint64_t addr=paging_vm_map(s,count,3);
    if((int64_t)addr<0){if(pages)named_drop(i);named_unlock();return addr;}
    unsigned slot=slot_of(addr);
    for(unsigned j=0;j<count;j++){
        if(!ref_add(n->frame[j],0)){
            paging_vm_unmap(s,addr,count);if(pages)named_drop(i);named_unlock();return (uint64_t)-12;
        }
        *pte(s,slot+j)=n->frame[j]|PRESENT|WRITE|4|NX|REF_PAGE;
    }
    s->shared|=((1ULL<<count)-1)<<(slot-MAP_SLOT);
    named_unlock();return addr;
}
int paging_named_unlink(const char *name,unsigned uid){
    named_lock();
    for(unsigned i=0;i<NAMED_MAX;i++)if(named[i]&&named_equal(name,named[i]->name)){
        if(named[i]->uid!=uid){named_unlock();return -13;}
        int ok=named_drop(i);named_unlock();return ok?0:-5;
    }
    named_unlock();return -2;
}

int paging_context_test(void){
    unsigned before=physical_available();
    uintptr_t frame=physical_alloc();if(!frame)return 0;
    for(unsigned i=0;i<32;i++){
        struct user_space s={0};
        if(!paging_space_create(&s,0,frame,0)||!paging_space_enter(&s))return 0;
        if(raw_cr3()!=(s.root|paging_pcid_enabled()))return 0;
        if(!paging_user_leave(&s)||raw_cr3()!=kernel_phys(pml4)||!paging_space_destroy(&s))return 0;
    }
    return physical_free(frame)&&physical_available()==before&&memory_audit();
}

static uint64_t iommu_pt[ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_iommu_mmio(uint64_t phys,unsigned pages){
    if(read_cr3()!=kernel_phys(pml4)||usb_pd[6]||!pages||pages>4||phys<0x40000000ULL||phys>0x100000000ULL-pages*PAGE||(phys&(PAGE-1)))return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=kernel_phys(usb_pd))return 0;
    for(unsigned i=0;i<pages;i++)iommu_pt[i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[6]=kernel_phys(iommu_pt)|PRESENT|WRITE;
    pdpt[3]=kernel_phys(usb_pd)|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"(kernel_phys(pml4)):"memory");
    return 0xc0c00000ULL;
}
