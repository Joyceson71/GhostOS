#include "paging.h"
#include "memory.h"

#define PAGE 4096ULL
#define PRESENT 1ULL
#define WRITE 2ULL
#define HUGE 128ULL
#define NX (1ULL<<63)
#define FRAME_MASK 0x000ffffffffff000ULL
#define ZERO_COW 0x200ULL
#define CACHED_RX 0x400ULL
#define HEAP_SLOT 16u
#define MAP_SLOT 48u
static const uint8_t zero_page[4096] __attribute__((aligned(4096),used))={0};
#define LOW_TABLES 8
#define ENTRIES 512
static uint64_t pml4[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pdpt[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pt[LOW_TABLES][ENTRIES] __attribute__((aligned(4096)));
extern char __text_start[],__text_end[],__ro_start[],__ro_end[],__image_end[];

int paging_protect(void) {
    uint32_t a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"0"(0x80000001u),"2"(0));
    if(!(d&(1u<<20)))return 0; /* Require hardware NX support. */
    uintptr_t ts=(uintptr_t)__text_start,te=(uintptr_t)__text_end;
    uintptr_t rs=(uintptr_t)__ro_start,re=(uintptr_t)__ro_end;
    if((ts|te|rs|re)&(PAGE-1)||ts<0x100000||ts>=te||te>rs||rs>=re||
       re>(uintptr_t)__image_end||(uintptr_t)__image_end>LOW_TABLES*ENTRIES*PAGE)return 0;
    pml4[0]=(uintptr_t)pdpt|PRESENT|WRITE;
    pdpt[0]=(uintptr_t)pd|PRESENT|WRITE;
    for(unsigned i=0;i<ENTRIES;i++){
        if(i>=LOW_TABLES){
            pd[i]=(uint64_t)i*ENTRIES*PAGE|PRESENT|WRITE|HUGE|NX;
            continue;
        }
        pd[i]=(uintptr_t)pt[i]|PRESENT|WRITE;
        for(unsigned j=0;j<ENTRIES;j++){
            uintptr_t addr=((uintptr_t)i*ENTRIES+j)*PAGE;
            if(!addr){pt[i][j]=0;continue;}
            uint64_t flags=PRESENT|WRITE|NX;
            if(addr>=ts&&addr<te)flags=PRESENT;
            else if((addr>=rs&&addr<re)||(addr>=0x100000&&addr<ts))flags=PRESENT|NX;
            pt[i][j]=addr|flags;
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
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    __asm__ volatile("mov %%cr3,%0":"=r"(cr3));
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("rdmsr":"=a"(lo),"=d"(hi):"c"(0xc0000080u));
    return cr3==(uintptr_t)pml4&&(cr0&(1ULL<<16))&&(lo&(1u<<11));
}


/* Every resident process owns four physical page table pages. */
static uintptr_t read_cr3(void) {
    uintptr_t active;__asm__ volatile("mov %%cr3,%0":"=r"(active));return active;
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
static int image_drop(uint64_t e){
    if(!(e&PRESENT)||(e&ZERO_COW))return 1;
    return e&CACHED_RX?cache_put(e&FRAME_MASK):physical_free(e&FRAME_MASK);
}
unsigned paging_cache_stat(unsigned which){
    cache_lock();unsigned v=which==0?cache_live:which==1?cache_refs:cache_hits;cache_unlock();return v;
}
static int destroy_claimed(struct user_space *s){
    uintptr_t pages[]={s->root,s->l3,s->l2,s->l1};
    int ok=1;
    if(s->l1){
        uint64_t *l1=(uint64_t *)s->l1;
        for(unsigned i=8;i<ENTRIES;i++){
            uint64_t e=l1[i];
            if(!image_drop(e))ok=0;
            l1[i]=0;
        }
    }
    for(unsigned i=0;i<4;i++)if(pages[i]){
        volatile uint64_t *p=(volatile uint64_t *)pages[i];
        for(unsigned j=0;j<ENTRIES;j++)p[j]=0;
        if(!physical_free(pages[i]))ok=0;
    }
    s->root=s->l3=s->l2=s->l1=0;s->heap_pages=0;s->regions=0;release(s);return ok;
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
    if(read_cr3()!=(uintptr_t)pml4||
       (code&&!valid_frame(code))||!valid_frame(stack)||code==stack||
       (data&&(!valid_frame(data)||data==code||data==stack))||!claim(s,2))return 0;
    if(s->root||s->l3||s->l2||s->l1){release(s);return 0;}
    s->root=physical_alloc();s->l3=physical_alloc();s->l2=physical_alloc();s->l1=physical_alloc();
    if(!s->root||!s->l3||!s->l2||!s->l1){destroy_claimed(s);return 0;}
    uint64_t *l4=(uint64_t *)s->root,*l3=(uint64_t *)s->l3,
             *l2=(uint64_t *)s->l2,*l1=(uint64_t *)s->l1;
    l4[0]=s->l3|PRESENT|WRITE|4;
    l3[0]=(uintptr_t)pd|PRESENT|WRITE;
    l3[2]=pdpt[2]; /* supervisor-only framebuffer window */
    l3[1]=s->l2|PRESENT|WRITE|4;
    l2[0]=s->l1|PRESENT|WRITE|4;
    if(code)l1[0]=code|PRESENT|4;
    l1[2]=stack|PRESENT|WRITE|4|NX;
    if(data)l1[4]=data|PRESENT|WRITE|4|NX;
    release(s);return 1;
}
int paging_space_enter(struct user_space *s){
    if(read_cr3()!=(uintptr_t)pml4||!claim(s,1))return 0;
    if(!valid_frame(s->root)){release(s);return 0;}
    __asm__ volatile("mov %0,%%cr3"::"r"(s->root):"memory");return 1;
}
int paging_user_leave(struct user_space *s){
    if(__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE)!=1||read_cr3()!=s->root)return 0;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    release(s);return 1;
}
/* A process address space is exclusive to one CPU. Inactive mutations
 * cannot race entry or destruction; CR3 reload flushes non-global entries. */
int paging_space_shared(struct user_space *s,uintptr_t frame){
    if(read_cr3()!=(uintptr_t)pml4||(frame&&!valid_frame(frame))||!claim(s,2))return 0;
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
    if(read_cr3()!=(uintptr_t)pml4||pdpt[2]||phys<0x40000000ULL||
       phys>=0x100000000ULL||!bytes||bytes>0x100000000ULL-phys)return 0;
    uint64_t offset=phys&(PAGE-1),base=phys-offset;
    if(bytes+offset>FB_TABLES*ENTRIES*PAGE)return 0;
    unsigned pages=(unsigned)((bytes+offset+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++){
        unsigned t=i/ENTRIES;
        fb_pd[t]=(uintptr_t)fb_pt[t]|PRESENT|WRITE;
        fb_pt[t][i%ENTRIES]=(base+i*PAGE)|PRESENT|WRITE|NX|0x18;
    }
    pdpt[2]=(uintptr_t)fb_pd|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    return FB_VIRTUAL+offset;
}

#define USB_VIRTUAL 0xc0000000ULL
static uint64_t usb_pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t usb_pt[ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_usb_mmio(uint64_t phys,uint64_t bytes){
    if(read_cr3()!=(uintptr_t)pml4||usb_pd[0]||phys<0x40000000ULL||
       phys>=0x1000000000000ULL||(phys&(PAGE-1))||!bytes||bytes>0x200000||
       bytes>0x1000000000000ULL-phys)return 0;
    unsigned pages=(unsigned)((bytes+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++)usb_pt[i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[0]=(uintptr_t)usb_pt|PRESENT|WRITE;
    pdpt[3]=(uintptr_t)usb_pd|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    return USB_VIRTUAL;
}

/* Independent audio aperture within the existing supervisor-only MMIO region. */
static uint64_t hda_pt[ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_hda_mmio(uint64_t phys,uint64_t bytes){
    if(read_cr3()!=(uintptr_t)pml4||usb_pd[1]||phys<0x40000000ULL||
       phys>=0x1000000000000ULL||(phys&(PAGE-1))||!bytes||bytes>0x200000||
       bytes>0x1000000000000ULL-phys)return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=(uintptr_t)usb_pd)return 0;
    unsigned pages=(unsigned)((bytes+PAGE-1)/PAGE);
    for(unsigned i=0;i<pages;i++)hda_pt[i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[1]=(uintptr_t)hda_pt|PRESENT|WRITE;
    pdpt[3]=(uintptr_t)usb_pd|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    return 0xc0200000ULL;
}

static uint64_t storage_pt[2][ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_storage_mmio(unsigned which,uint64_t phys,uint64_t bytes){
    if(which>=2||read_cr3()!=(uintptr_t)pml4||usb_pd[2+which]||
       phys<0x40000000ULL||phys>=0x1000000000000ULL||
       (phys&(PAGE-1))||!bytes||bytes>0x200000||bytes>0x1000000000000ULL-phys)return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=(uintptr_t)usb_pd)return 0;
    for(unsigned i=0;i<(bytes+PAGE-1)/PAGE;i++)storage_pt[which][i]=(phys+i*PAGE)|PRESENT|WRITE|NX|0x18;
    usb_pd[2+which]=(uintptr_t)storage_pt[which]|PRESENT|WRITE;
    pdpt[3]=(uintptr_t)usb_pd|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    return 0xc0400000ULL+which*0x200000ULL;
}

static uint64_t apic_pt[2][ENTRIES] __attribute__((aligned(4096)));
uintptr_t paging_apic_mmio(unsigned which,uint64_t phys){
    if(which>=2||read_cr3()!=(uintptr_t)pml4||usb_pd[4+which]||
       phys<0x40000000ULL||phys>=0x100000000ULL||(phys&(PAGE-1)))return 0;
    if(pdpt[3]&&(pdpt[3]&~0xfffULL)!=(uintptr_t)usb_pd)return 0;
    apic_pt[which][0]=phys|PRESENT|WRITE|NX|0x18;
    usb_pd[4+which]=(uintptr_t)apic_pt[which]|PRESENT|WRITE;
    pdpt[3]=(uintptr_t)usb_pd|PRESENT|WRITE;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    return 0xc0800000ULL+which*0x200000ULL;
}

/* Reserved conventional RAM used only by the AP real-mode trampoline.
 * Never make the page writable and executable simultaneously. */
uintptr_t paging_smp_root(void){return (uintptr_t)pml4;}
int paging_smp_trampoline(unsigned executable){
    if(read_cr3()!=(uintptr_t)pml4)return 0;
    pt[0][8]=0x8000|PRESENT|(executable?0:WRITE|NX);
    __asm__ volatile("invlpg (%0)"::"r"((uintptr_t)0x8000):"memory");
    return 1;
}

/* Only the isolated AP scheduler needs the supervisor LAPIC aperture
 * during Ring 3 execution. No user permission is set on the PDPT entry. */
int paging_mp_space(struct user_space *s){
    if(read_cr3()!=(uintptr_t)pml4||!pdpt[3]||!claim(s,2))return 0;
    if(!valid_frame(s->l3)){release(s);return 0;}
    ((uint64_t *)s->l3)[3]=pdpt[3]&~4ULL;
    release(s);return 1;
}

/* Single supervisor-only shared test aperture. BSP serializes updates;
 * caller must complete remote invalidation before freeing either frame. */
static uint64_t probe_pt[ENTRIES] __attribute__((aligned(4096)));
void paging_invalidate(uintptr_t addr){__asm__ volatile("invlpg (%0)"::"r"(addr):"memory");}
int paging_probe_map(uintptr_t frame){
    if(read_cr3()!=(uintptr_t)pml4||!pdpt[3]||(frame&&!valid_frame(frame)))return 0;
    usb_pd[6]=(uintptr_t)probe_pt|PRESENT|WRITE;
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
    if(slot>=HEAP_SLOT&&slot<HEAP_SLOT+VM_HEAP_MAX)return slot-HEAP_SLOT<s->heap_pages;
    if(slot>=MAP_SLOT&&slot<MAP_SLOT+VM_MAP_MAX)return (s->regions>>(slot-MAP_SLOT))&1;
    return 0;
}
static int drop_slot(struct user_space *s,unsigned slot){
    uint64_t *l1=(uint64_t *)s->l1,e=l1[slot];
    l1[slot]=0;
    paging_invalidate(0x40000000ULL+(uint64_t)slot*PAGE);
    return !(e&PRESENT)||(e&ZERO_COW)||physical_free(e&FRAME_MASK);
}
uint64_t paging_vm_heap(struct user_space *s,uint64_t pages){
    if(!vm_owner(s))return (uint64_t)-13;
    if(pages==UINT64_MAX)return VM_HEAP_BASE+(uint64_t)s->heap_pages*PAGE;
    if(pages>VM_HEAP_MAX)return (uint64_t)-22;
    /* UINT64_MAX queries; zero releases the entire heap. */
    {
        for(unsigned i=(unsigned)pages;i<s->heap_pages;i++)if(!drop_slot(s,HEAP_SLOT+i))return (uint64_t)-5;
        s->heap_pages=(unsigned)pages;
    }
    return VM_HEAP_BASE+(uint64_t)s->heap_pages*PAGE;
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
    s->regions&=~mask;return 0;
}
int paging_vm_fault(struct user_space *s,uintptr_t addr,uint64_t error){
    /* user read/write only; no instruction fetch, reserved-bit or PK faults */
    if(!vm_owner(s)||(error&~7ULL)||!(error&4)||addr<VM_HEAP_BASE||addr>=VM_MAP_BASE+VM_MAP_MAX*PAGE)return 0;
    unsigned slot=(unsigned)((addr-0x40000000ULL)/PAGE);
    if(!reserved_slot(s,slot))return 0;
    uint64_t *l1=(uint64_t *)s->l1,e=l1[slot];
    if(!(error&1)){
        if(e)return 0;
        if(error&2){
            uintptr_t frame=physical_alloc();if(!frame)return 0;
            l1[slot]=frame|PRESENT|WRITE|4|NX;
        }else l1[slot]=(uintptr_t)zero_page|PRESENT|4|NX|ZERO_COW;
        s->demand_faults++;
    }else{
        if(!(error&2)||!(e&ZERO_COW)||(e&FRAME_MASK)!=(uintptr_t)zero_page)return 0;
        uintptr_t frame=physical_alloc();if(!frame)return 0;
        /* Source is the immutable all-zero frame. Allocation already copied
           its contents by zeroing, before publishing the writable PTE. */
        l1[slot]=frame|PRESENT|WRITE|4|NX;
        s->cow_faults++;
    }
    paging_invalidate(addr);return 1;
}
int paging_vm_access(struct user_space *s,uintptr_t addr,uint64_t len,int write){
    if(!vm_owner(s)||!len||addr<VM_HEAP_BASE||addr>=VM_MAP_BASE+VM_MAP_MAX*PAGE||
       len>VM_MAP_BASE+VM_MAP_MAX*PAGE-addr)return 0;
    unsigned first=(unsigned)((addr-0x40000000ULL)/PAGE),last=(unsigned)((addr+len-1-0x40000000ULL)/PAGE);
    /* Only resident pages may be copied by kernel syscalls. */
    uint64_t *l1=(uint64_t *)s->l1;
    for(unsigned i=first;i<=last;i++)if(!reserved_slot(s,i)||!(l1[i]&PRESENT)||(write&&!(l1[i]&WRITE)))return 0;
    return 1;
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
    if(index<1||index>3||read_cr3()!=(uintptr_t)pml4||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;
    unsigned slot=6+2*index;
    if(l1[slot]){release(s);return 0;}
    uintptr_t frame=physical_alloc();
    if(frame)l1[slot]=frame|PRESENT|WRITE|4|NX;
    release(s);return frame!=0;
}
int paging_thread_enter(struct user_space *s){
    if(read_cr3()!=(uintptr_t)pml4)return 0;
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
    __asm__ volatile("mov %0,%%cr3"::"r"(s->root):"memory");return 1;
}
int paging_thread_leave(struct user_space *s){
    unsigned n=__atomic_load_n(&s->busy,__ATOMIC_ACQUIRE);
    if(n<3||read_cr3()!=s->root)return 0;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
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
    if(read_cr3()!=(uintptr_t)pml4||addr<0x40080000ULL||addr>=0x40200000ULL||(addr&(PAGE-1))||
       !mem||mem>32768||file>mem||mem>0x40200000ULL-addr||(file&&!bytes)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;unsigned slot=(addr-0x40000000ULL)/PAGE,n=(mem+PAGE-1)/PAGE;
    for(unsigned i=0;i<n;i++)if(l1[slot+i]){release(s);return 0;}
    for(unsigned i=0;i<n;i++){
        uint64_t off=i*PAGE;
        unsigned nbytes=off<file?(unsigned)(file-off>PAGE?PAGE:file-off):0;
        int cached=!write&&addr>=0x400a0000ULL;
        uintptr_t frame=cached?cache_get(nbytes?bytes+off:0,nbytes):physical_alloc();
        if(!frame){
            for(unsigned j=0;j<i;j++){uint64_t e=l1[slot+j];l1[slot+j]=0;if(!image_drop(e)){release(s);return 0;}}
            release(s);return 0;
        }
        if(!cached)for(unsigned j=0;j<nbytes;j++)((uint8_t *)frame)[j]=bytes[off+j];
        l1[slot+i]=frame|PRESENT|4|(write?WRITE|NX:0)|(cached?CACHED_RX:0);
    }
    release(s);return 1;
}
int paging_image_access(const struct user_space *s,uintptr_t addr,uint64_t len,int write){
    if(!s->root||read_cr3()!=s->root||!len||addr<0x40080000ULL||addr>=0x40200000ULL||len>0x40200000ULL-addr)return 0;
    uint64_t *l1=(uint64_t *)s->l1;
    for(unsigned i=(addr-0x40000000ULL)/PAGE;i<=(addr+len-1-0x40000000ULL)/PAGE;i++)
        if(!(l1[i]&PRESENT)||!(l1[i]&4)||(write&&!(l1[i]&WRITE)))return 0;
    return 1;
}
int paging_image_reloc(struct user_space *s,uintptr_t addr,uint64_t value){
    if(read_cr3()!=(uintptr_t)pml4||addr<0x40080000ULL||addr>=0x40200000ULL||(addr&7)||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t e=((uint64_t *)s->l1)[(addr-0x40000000ULL)/PAGE];
    if((e&(PRESENT|WRITE|NX|4))!=(PRESENT|WRITE|NX|4)){release(s);return 0;}
    *(uint64_t *)(uintptr_t)((e&FRAME_MASK)+(addr&(PAGE-1)))=value;
    release(s);return 1;
}

/* Only the inactive, exclusively owned process can roll back library maps.
 * The executable, heap and stack regions are untouched. */
int paging_library_clear(struct user_space *s){
    if(read_cr3()!=(uintptr_t)pml4||!claim(s,2))return 0;
    if(!valid_frame(s->l1)){release(s);return 0;}
    uint64_t *l1=(uint64_t *)s->l1;int ok=1;
    for(unsigned i=160;i<ENTRIES;i++){
        uint64_t e=l1[i];l1[i]=0;if(!image_drop(e))ok=0;
    }
    release(s);return ok;
}
