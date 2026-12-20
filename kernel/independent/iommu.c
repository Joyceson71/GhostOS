#include "iommu.h"
#include "dma_policy.h"
#include "iova_plan.h"
#include "dma_stage.h"
#include "amd_controller.h"
#include "acpi.h"
#include "paging.h"
#include "layout.h"
#include "hal.h"
#include "console.h"
#include "smp.h"
#include "memory.h"
#define PAGE 4096u
#define LIMIT 2000000u
static unsigned locked,active,mapped,stage,backend;
#ifdef GHOST_HW_LAB
static uintptr_t regs;
/* Intel legacy VT-d, single validated unit, segment zero, bus zero.
 * Only static, page-isolated NVMe buffers are mapped. Tables themselves
 * are not accessible through any device context. Never enable on hardware. */
static uint64_t root[512] __attribute__((aligned(PAGE)));
static uint64_t context[512] __attribute__((aligned(PAGE)));
static uint64_t l4[512] __attribute__((aligned(PAGE)));
static uint64_t l3[512] __attribute__((aligned(PAGE)));
static uint64_t l2[512] __attribute__((aligned(PAGE)));
static uint64_t leaf[8][512] __attribute__((aligned(PAGE)));
static unsigned fault_offset,fault_count,requester;
static uint32_t rd32(unsigned off){return *(volatile uint32_t *)(regs+off);}
static uint64_t rd64(unsigned off){return *(volatile uint64_t *)(regs+off);}
static void wr32(unsigned off,uint32_t v){*(volatile uint32_t *)(regs+off)=v;}
static void wr64(unsigned off,uint64_t v){*(volatile uint64_t *)(regs+off)=v;}
static int wait32(unsigned off,uint32_t mask,uint32_t value){
    for(unsigned i=0;i<LIMIT;i++){if((rd32(off)&mask)==value)return 1;__asm__ volatile("pause");}
    return 0;
}
static int invalidate(unsigned off,uint64_t cmd,unsigned shift){
    wr64(off,cmd);
    for(unsigned i=0;i<LIMIT;i++){
        uint64_t v=rd64(off);
        if(!(v>>63))return ((v>>shift)&3)==1;
        __asm__ volatile("pause");
    }
    return 0;
}
static int map_page(const struct dma_page *p){
    uintptr_t addr=kernel_phys(p->base);
    if(!p->base||addr<0x100000||addr>=0x1000000||(addr&4095)||!p->permissions||p->permissions>3)return 0;
    unsigned i=addr>>21,j=(addr>>12)&511;
    if(leaf[i][j])return 0;
    l2[i]=kernel_phys(leaf[i])|3;
    leaf[i][j]=addr|p->permissions;mapped++;
    return 1;
}
/* AMD-Vi legacy host translation, QEMU only, bus 0 without bridges.
 * Valid non-translating DTEs are NOT deny entries; set V=1, TV=0 for
 * every unassigned requester. Physical activation remains disabled. */
#define AMD_PERM(n) ((uint64_t)(n)<<61)
#define AMD_CMD_HEAD 0x2000
#define AMD_CMD_TAIL 0x2008
#define AMD_EVT_HEAD 0x2010
#define AMD_EVT_TAIL 0x2018
#define AMD_STATUS 0x2020
static struct amd_controller amd0;
/* AMD MMIO is owned by its controller context, not the Intel backend. */
static uint64_t amd_read(struct amd_controller *c,unsigned off){return *(volatile uint64_t *)(c->regs+off);}
static void amd_write(struct amd_controller *c,unsigned off,uint64_t value){*(volatile uint64_t *)(c->regs+off)=value;}
static int amd_wait_status(struct amd_controller *c,uint64_t mask,uint64_t value){
    for(unsigned i=0;i<LIMIT;i++){if((amd_read(c,AMD_STATUS)&mask)==value)return 1;__asm__ volatile("pause");}
    return 0;
}
#define DMA_SLOTS DMA_LAB_SLOTS
#define DMA_LEAVES DMA_LAB_LEAVES
#define DMA_IOVA 0x1000000u
_Static_assert(DMA_SLOTS<=IOVA_MAX_PAGES,"IOVA planner capacity");
_Static_assert(DMA_LEAVES<=DMA_STAGE_MAX && DMA_BATCH_MAX<=DMA_STAGE_MAX,"bounded staging capacity");
_Static_assert(DMA_LAB_LEAF_PAGES==512u && DMA_SLOTS%DMA_LAB_LEAF_PAGES==0,"complete AMD-Vi leaves");
_Static_assert(DMA_IOVA>=DMA_STATIC_HIGH && !(DMA_IOVA&((1u<<21)-1)),"dynamic IOVA must follow static mappings on a leaf boundary");
_Static_assert((DMA_IOVA>>21)+DMA_LEAVES<=512u,"dynamic leaves must fit in the first middle-level table");
struct dma_slot {uintptr_t frame;uint64_t token;};
/* Each leaf is an allocator-owned, identity-mapped frame; an empty leaf
 * has no backing frame or middle-level link. */
struct dma_leaf {uintptr_t frame;unsigned used;};
struct amd_space {
    uint64_t top[512],mid[512],pt[8][512];
    struct dma_leaf dynamic[DMA_LEAVES];
    struct dma_slot slots[DMA_SLOTS];
    unsigned allocated;
    unsigned sid,live,revoked,pages,fault,zero,changes;
    uintptr_t suspended;uint64_t saved;
    uintptr_t address;
} __attribute__((aligned(PAGE)));
static struct amd_space spaces[2];
static uint64_t amd_leaf_link(uintptr_t frame){return frame|AMD_PERM(3)|(1ULL<<9)|1;}
static uint64_t *amd_dynamic_pte(struct amd_space *s,unsigned i){
    uintptr_t frame=s->dynamic[i/DMA_LAB_LEAF_PAGES].frame;
    return frame?(uint64_t *)frame+i%DMA_LAB_LEAF_PAGES:0;
}
static unsigned amd_live_leaves(const struct amd_space *s){
    unsigned n=0;
    for(unsigned l=0;l<DMA_LEAVES;l++)if(s->dynamic[l].frame)n++;
    return n;
}
/* Audit software ownership against both levels of hardware metadata
 * before any normal transaction. Quarantined or failed domains are never
 * sent through this path: their ambiguous frames remain reserved. */
static void amd_audit_dynamic(struct amd_space *s,struct iova_occupancy *occupied){
    unsigned allocated=0;
    for(unsigned l=0;l<DMA_LEAVES;l++){
        struct dma_leaf *leaf=&s->dynamic[l];
        uintptr_t frame=leaf->frame;
        if((frame&&(frame<DMA_STATIC_HIGH||frame>=0x40000000u||(frame&(PAGE-1))||!leaf->used))||
           (!frame&&leaf->used)||leaf->used>DMA_LAB_LEAF_PAGES||
           s->mid[(DMA_IOVA>>21)+l]!=(frame?amd_leaf_link(frame):0))
            memory_corruption(MEM_CORRUPT_METADATA);
        unsigned count=0;
        for(unsigned j=0;j<DMA_LAB_LEAF_PAGES;j++){
            unsigned i=l*DMA_LAB_LEAF_PAGES+j;
            struct dma_slot *slot=&s->slots[i];
            uint64_t pte=frame?((uint64_t *)frame)[j]:0;
            if(slot->frame){
                if(!slot->token||!(pte&1)||!(pte&AMD_PERM(3))||
                   (pte&UINT64_C(0x000ffffffffff000))!=slot->frame)
                    memory_corruption(MEM_CORRUPT_METADATA);
                if(occupied)iova_mark(occupied,i);
                count++;
            }else if(slot->token||pte)memory_corruption(MEM_CORRUPT_METADATA);
        }
        if(count!=leaf->used)memory_corruption(MEM_CORRUPT_METADATA);
        allocated+=count;
    }
    if(allocated!=s->allocated)memory_corruption(MEM_CORRUPT_METADATA);
}
static unsigned sid_of(struct pci_device d){return ((unsigned)d.bus<<8)|(d.slot<<3)|d.fn;}
static struct amd_space *space_for(struct pci_device d){
    unsigned sid=sid_of(d);
    for(unsigned i=0;i<2;i++)if(spaces[i].live&&spaces[i].sid==sid)return &spaces[i];
    return 0;
}
static unsigned did(struct amd_space *s){return (unsigned)(s-spaces)+1;}
/* Unknown requester, malformed event ring or failed fence: stop bus
 * mastering on both known requesters immediately. Keep translation on
 * and never attach another device after this global failure. */
static void amd_global_fail(void){
    amd0.bad=1;
    for(unsigned i=0;i<2;i++)if(spaces[i].live){
        unsigned sid=spaces[i].sid;
        struct pci_device d={(uint8_t)(sid>>8),(uint8_t)((sid>>3)&31),(uint8_t)(sid&7)};
        pci_command(d,(uint16_t)pci_read(d,4)&~4u);
    }
}
static uint64_t dma_token;
static int amd_enqueue(struct amd_controller *ctl,uint64_t first,uint64_t second){
    unsigned next=(ctl->tail+16)&4095;
    /* A full ring is normal under load. Wait boundedly for a validated
     * consumer offset instead of treating temporary backpressure as failure. */
    unsigned ready=0;
    for(unsigned i=0;i<LIMIT;i++){
        uint64_t head=amd_read(ctl,AMD_CMD_HEAD);
        if(!dma_ring_offset(head))return 0;
        if(head!=next){ready=1;break;}
        __asm__ volatile("pause");
    }
    if(!ready)return 0;
    ctl->cmd[ctl->tail/16][0]=first;ctl->cmd[ctl->tail/16][1]=second;
    hal_barrier();ctl->tail=next;amd_write(ctl,AMD_CMD_TAIL,ctl->tail);ctl->commands++;return 1;
}
static int amd_fence(struct amd_controller *ctl){
    if(ctl->cookie==UINT64_MAX)return 0;
    uint64_t cookie=++ctl->cookie;
    if(!amd_enqueue(ctl,(1ULL<<60)|kernel_phys(&ctl->completion)|1,cookie))return 0;
    for(unsigned i=0;i<LIMIT;i++){
        uint64_t head=amd_read(ctl,AMD_CMD_HEAD);
        if(!dma_ring_offset(head))return 0;
        if(ctl->completion==cookie&&head==ctl->tail){hal_barrier();return 1;}
        __asm__ volatile("pause");
    }
    return 0;
}
static int amd_invalidate(struct amd_controller *ctl,unsigned sid,unsigned domain){
    /* Boot-time ring seeding is exclusive. Once published, serialize the
     * entire invalidation and completion transaction per controller. */
    uintptr_t flags;
    __asm__ volatile("pushfq; pop %0; cli":"=r"(flags)::"memory");
    spin_guard_lock(&ctl->command_guard);
    /* Invalidate the DTE, domain translations, then wait for a
     * hardware-written completion token (not merely command submission). */
    int ok=!ctl->bad&&amd_enqueue(ctl,(2ULL<<60)|sid,0)&&
           amd_enqueue(ctl,(3ULL<<60)|((uint64_t)domain<<32),0x7ffffffffffff003ULL)&&amd_fence(ctl);
    spin_guard_unlock(&ctl->command_guard);
    if(flags&(1u<<9))__asm__ volatile("sti":::"memory");
    return ok;
}
static int amd_prepare(struct amd_space *s,const struct dma_page *pages,unsigned n){
    struct dma_plan_page plan[DMA_STATIC_MAX];
    if(!pages||!n||n>DMA_STATIC_MAX||s->live||s->pages)return 0;
    for(unsigned i=0;i<n;i++){
        if(!pages[i].base)return 0;
        plan[i]=(struct dma_plan_page){kernel_phys(pages[i].base),pages[i].permissions};
    }
    if(!dma_plan_valid(plan,n))return 0;
    for(unsigned k=0;k<n;k++){
        uintptr_t addr=plan[k].address;
        unsigned i=addr>>21,j=(addr>>12)&511;
        for(unsigned t=0;t<2;t++)if(spaces[t].pt[i][j])return 0;
    }
    /* No validation or allocation can fail past this point. */
    for(unsigned k=0;k<n;k++){
        uintptr_t addr=plan[k].address;
        unsigned i=addr>>21,j=(addr>>12)&511;
        s->mid[i]=kernel_phys(s->pt[i])|AMD_PERM(3)|(1ULL<<9)|1;
        s->pt[i][j]=addr|AMD_PERM(plan[k].permissions)|1;
    }
    s->pages=n;
    return 1;
}
static int amd_attach(struct pci_device dev,const struct dma_page *pages,unsigned n,unsigned usb){
    if(usb>=2||dev.bus||dev.slot>=32||dev.fn>=8||amd0.bad||space_for(dev))return 0;
    struct amd_space *s=&spaces[usb];
    /* Never stage translations for a requester still mastering the bus. */
    if((pci_read(dev,4)&4)||!amd_prepare(s,pages,n))return 0;
    s->sid=sid_of(dev);
    /* Dynamic leaves remain absent until an allocation needs them. */
    s->top[0]=kernel_phys(s->mid)|AMD_PERM(3)|(2ULL<<9)|1;
    s->live=1;
    amd0.dte[s->sid][1]=did(s);
    hal_barrier();
    amd0.dte[s->sid][0]=kernel_phys(s->top)|AMD_PERM(3)|(3ULL<<9)|3;
    hal_barrier();
    return 1;
}
static int amd_domain(struct pci_device dev,const struct dma_page *pages,unsigned n,unsigned usb){
    unsigned unit,cap;
    unsigned sid=sid_of(dev),owner,effective,route_cap;
    uint64_t base=acpi_ivrs_device(sid,&unit,&cap);
    if(!base||!pci_bus_zero_only())return 0;
    /* Keep the narrow lab allowlist and require independent route agreement
     * before touching PCI configuration, MMIO or a domain table. */
    if(acpi_ivrs_route_info(sid,&owner,&effective,&route_cap)!=base||
       owner!=unit||route_cap!=cap||effective!=sid)return 0;
    if(!locked&&pci_bound_count())return 0;
    if(locked){
        if(!active||backend!=2||amd0.bad||base!=amd0.base||unit!=amd0.unit||cap!=amd0.cap)return 0;
        if(!amd_attach(dev,pages,n,usb))return 0;
        if(!amd_invalidate(&amd0,sid_of(dev),usb+1)){amd_global_fail();return 0;}
        return 1;
    }
    struct pci_device ivhd={0,(uint8_t)(unit>>3),(uint8_t)(unit&7)};
    /* AMD IOMMU PCI capability, not just a firmware-provided address. */
    uint32_t id=pci_read(ivhd,0),c=pci_read(ivhd,cap);
    if(id!=0x14191022u||(c&255)!=0x0f||((c>>16)&7)!=3)return 0;
    uint64_t bar=((uint64_t)pci_read(ivhd,cap+8)<<32)|(pci_read(ivhd,cap+4)&~0x3fffULL);
    if(bar!=base)return 0;
    amd0.regs=paging_iommu_mmio(base,4);if(!amd0.regs)return 0;
    stage=2;
    if(amd_read(&amd0,0x18)&((1ULL<<12)|5)||amd_read(&amd0,AMD_STATUS)&24||amd_read(&amd0,0x20)&1)return 0;
    locked=1;backend=2;stage=3;
    amd0.base=base;amd0.unit=unit;amd0.cap=cap;
    /* Allocator frames are identity mapped. Keep pinned even on timeout. */
    amd0.dte=(uint64_t (*)[4])physical_pin_run(sizeof(amd_table)/PAGE);
    if(!amd0.dte)return 0;
    amd_init_table(&amd0);
    if(!amd_attach(dev,pages,n,usb))return 0;
    hal_barrier();
    amd_write(&amd0,0x00,(uintptr_t)amd0.dte|AMD_DTE_SIZE_FIELD);
    amd_write(&amd0,0x08,kernel_phys(amd0.cmd)|(8ULL<<56)); /* 256 16-byte entries */
    amd_write(&amd0,0x10,kernel_phys(amd0.evt)|(8ULL<<56));
    amd_write(&amd0,AMD_CMD_HEAD,0);amd_write(&amd0,AMD_CMD_TAIL,0);
    amd_write(&amd0,AMD_EVT_HEAD,0);amd_write(&amd0,AMD_EVT_TAIL,0);amd_write(&amd0,AMD_STATUS,7);
    stage=4;amd_write(&amd0,0x18,(1ULL<<12)|5);
    if(!amd_wait_status(&amd0,24,24)||!(amd_read(&amd0,0x18)&1)){amd_global_fail();return 0;}
    stage=5;
    /* Only bus zero is admitted by pci_bus_zero_only above. */
    for(unsigned i=0;i<256;i++)if(!amd_enqueue(&amd0,(2ULL<<60)|i,0)){amd_global_fail();return 0;}
    if(!amd_invalidate(&amd0,sid_of(dev),usb+1)||amd_read(&amd0,AMD_EVT_TAIL)){amd_global_fail();return 0;}
    stage=8;active=1;return 1;
}
static int amd_revoke(struct amd_space *s){
    if(s->revoked)return s->revoked==1;
    amd0.dte[s->sid][0]=1;amd0.dte[s->sid][1]=0;hal_barrier();
    s->revoked=amd_invalidate(&amd0,s->sid,did(s))?1:2;
    if(s->revoked!=1)amd_global_fail();
    return s->revoked==1;
}
static void amd_drain(void){
    uint64_t tail=amd_read(&amd0,AMD_EVT_TAIL);
    if(!dma_ring_offset(tail)||(amd_read(&amd0,AMD_STATUS)&1)){amd_global_fail();return;}
    hal_barrier();
    for(unsigned count=0;amd0.head!=tail&&count<256;count++){
        uint64_t first=amd0.evt[amd0.head/16][0],addr=amd0.evt[amd0.head/16][1];
        unsigned found=0;
        for(unsigned i=0;i<2;i++){
            struct amd_space *s=&spaces[i];
            if(s->live&&(first&65535)==s->sid&&(first>>60)==2){
                s->fault=1;if(!addr)s->zero=1;else s->address=addr;found=1;
            }
        }
        if(!found)amd_global_fail();
        amd0.head=(amd0.head+16)&4095;amd0.events++;
    }
    amd_write(&amd0,AMD_EVT_HEAD,amd0.head);
}
static int amd_fault(struct amd_space *s,uintptr_t address){
    amd_drain();
    int inv=amd_revoke(s);
    if(amd0.bad||!inv||!s->fault)return 0;
    if(s->address&&(s->address&~4095ULL)==(address&~4095ULL))return 1;
    if(s->zero&&!s->address){
        serial("AMD-Vi event address unavailable; lab trace required for exact match: ");
        console_number(address);serial("\r\n");return 2;
    }
    serial("AMD-Vi event address mismatch: reported ");console_number(s->address);
    serial(" expected ");console_number(address);serial(" zero records ");console_number(s->zero);serial("\r\n");
    return 0;
}

#endif
unsigned iommu_locked(void){return locked;}
unsigned iommu_active(void){return active;}
int iommu_nvme_domain(struct pci_device dev,const struct dma_page *pages,unsigned n){
#ifdef GHOST_HW_LAB
    if(!pci_is_kvm()||smp_ready()||dev.bus||dev.slot>=32||dev.fn>=8||!pages||n!=5)return 0;
    stage=1;
    uint64_t base=acpi_dmar_device((dev.slot<<3)|dev.fn);
    if(locked||!base)return amd_domain(dev,pages,n,0);
    if(pci_bound_count())return 0;
    /* No translation takeover from firmware, no physical or scalable
     * mode, no queued/interrupt remapping, no required write-buffer flush. */
    regs=paging_iommu_mmio(base,1);if(!regs)return 0;
    stage=2;
    uint32_t ver=rd32(0),status=rd32(0x1c);
    uint64_t cap=rd64(8),ecap=rd64(0x10);
    unsigned iotlb=((ecap>>8)&1023)*16+8;
    fault_offset=((cap>>24)&1023)*16;
    fault_count=((cap>>40)&255)+1;
    if(!ver||ver==UINT32_MAX||!(cap&(1ULL<<10))||(cap&(1ULL<<4))||
       (status&0x9f800000u)||iotlb<0x48||iotlb>4088||
       fault_offset<0x48||fault_offset>4096||fault_count>(4096-fault_offset)/16)return 0;
    stage=3;
    backend=1;locked=1; /* Never allow another binding after a partial activation. */
    for(unsigned i=0;i<n;i++)if(!map_page(&pages[i]))return 0;
    requester=(dev.slot<<3)|dev.fn;
    root[0]=kernel_phys(context)|1;
    context[2*requester]=kernel_phys(l4)|1;
    context[2*requester+1]=(1ULL<<8)|2; /* DID 1, 48-bit AGAW */
    l4[0]=kernel_phys(l3)|3;l3[0]=kernel_phys(l2)|3;
    if(!(ecap&1)){
        unsigned a,b,c,d;
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
        unsigned line=((b>>8)&255)*8;
        if(!(d&(1u<<19))||!line||line>4096||(line&(line-1)))return 0;
        const void *tables[]={root,context,l4,l3,l2,leaf};
        for(unsigned i=0;i<6;i++)for(unsigned j=0;j<(i==5?sizeof leaf:PAGE);j+=line)
            __asm__ volatile("clflush (%0)"::"r"((const uint8_t *)tables[i]+j):"memory");
        __asm__ volatile("mfence":::"memory");
    }
    hal_barrier();
    wr32(0x38,1u<<31); /* Poll faults, no fault MSI. */
    for(unsigned i=0;i<fault_count;i++)wr64(fault_offset+i*16+8,1ULL<<63);
    wr32(0x34,1);
    wr64(0x20,kernel_phys(root));
    stage=4;wr32(0x18,1u<<30);
    if(!wait32(0x1c,1u<<30,1u<<30))return 0;
    stage=5;if(!invalidate(0x28,(1ULL<<63)|(1ULL<<61),59))return 0;
    stage=6;if(!invalidate(iotlb,(1ULL<<63)|(1ULL<<60),57))return 0;
    stage=7;wr32(0x18,1u<<31);
    if(!wait32(0x1c,1u<<31,1u<<31))return 0;
    stage=8;active=1;
    return 1;
#else
    (void)dev;(void)pages;(void)n;return 0;
#endif
}
int iommu_usb_domain(struct pci_device dev,const struct dma_page *pages,unsigned n){
#ifdef GHOST_HW_LAB
    if(!pci_is_kvm()||smp_ready()||dev.bus||dev.slot>=32||dev.fn>=8||!pages||n<4||n>64)return 0;
    stage=1;
    return amd_domain(dev,pages,n,1);
#else
    (void)dev;(void)pages;(void)n;return 0;
#endif
}
/* Bounded runtime permission changes of a previously authorized,
 * dedicated DMA page. Callers must quiesce their own device queue.
 * No arbitrary physical-page mapping or cross-domain reuse. */
int iommu_suspend_page(struct pci_device d,const volatile void *page){
#ifdef GHOST_HW_LAB
    if(!active||backend!=2||amd0.bad||smp_ready())return 0;
    struct amd_space *s=space_for(d);uintptr_t addr=kernel_phys(page);
    if(!s||s->revoked||s->fault||s->suspended||addr<0x100000||addr>=0x1000000||(addr&4095))return 0;
    uint64_t *pte=&s->pt[addr>>21][(addr>>12)&511];
    if(!(*pte&1))return 0;
    s->suspended=addr;s->saved=*pte;*pte=0;hal_barrier();
    if(!amd_invalidate(&amd0,s->sid,did(s))){amd_global_fail();return 0;}
    s->changes++;return 1;
#else
    (void)d;(void)page;return 0;
#endif
}
int iommu_resume_page(struct pci_device d,const volatile void *page){
#ifdef GHOST_HW_LAB
    if(!active||backend!=2||amd0.bad||smp_ready())return 0;
    struct amd_space *s=space_for(d);uintptr_t addr=kernel_phys(page);
    if(!s||s->revoked||s->fault||!s->suspended||s->suspended!=addr)return 0;
    uint64_t *pte=&s->pt[addr>>21][(addr>>12)&511];
    if(*pte)return 0;
    *pte=s->saved;hal_barrier();
    if(!amd_invalidate(&amd0,s->sid,did(s))){amd_global_fail();return 0;}
    s->saved=0;s->suspended=0;s->changes++;return 1;
#else
    (void)d;(void)page;return 0;
#endif
}
/* Allocation is serialized on the lab BSP, and the driver must have
 * completed all accesses before release. On uncertain invalidation
 * keep the physical frame pinned and disable further DMA. */
static int buffer_alloc(struct pci_device d,const unsigned *permissions,struct dma_buffer *out,unsigned n,unsigned align,unsigned boundary,int extent){
#ifdef GHOST_HW_LAB
    if(!permissions||!out||!n||n>DMA_BATCH_MAX||!active||backend!=2||amd0.bad||smp_ready())return 0;
    struct amd_space *s=space_for(d);
    if(!s||s->revoked||s->fault||iommu_fault_pending(d)||dma_token>UINT64_MAX-n)return 0;
    unsigned indices[DMA_BATCH_MAX];
    struct iova_occupancy occupied={0};
    for(unsigned i=0;i<n;i++)if(!permissions[i]||permissions[i]>3)return 0;
    amd_audit_dynamic(s,&occupied);
    struct iova_window window={DMA_IOVA,DMA_SLOTS};
    if(extent){
        unsigned start;
        if(!iova_pick_extent(window,&occupied,n,align,boundary,&start))return 0;
        for(unsigned i=0;i<n;i++)indices[i]=start+i;
    }else if(!iova_pick_scatter(window,&occupied,n,indices))return 0;
    unsigned missing[DMA_LEAVES],needed=0,selected[DMA_LEAVES]={0};
    for(unsigned j=0;j<n;j++){
        unsigned l=indices[j]/DMA_LAB_LEAF_PAGES;
        if(!s->dynamic[l].frame&&!selected[l]){
            selected[l]=1;missing[needed++]=l;
        }
    }
    /* Reserve every required table and payload frame before publication.
     * OOM leaves both page tables and caller handles untouched. */
    struct dma_stage stage_frames;
    int claimed=dma_stage_claim(needed,n,&stage_frames,physical_alloc,physical_alloc_batch,physical_free);
    if(claimed<0)memory_corruption(MEM_CORRUPT_METADATA);
    if(!claimed)return 0;
    for(unsigned j=0;j<needed;j++)s->dynamic[missing[j]].frame=stage_frames.tables[j];
    for(unsigned j=0;j<n;j++){
        unsigned i=indices[j];
        uintptr_t frame=stage_frames.data[j];
        s->slots[i]=(struct dma_slot){frame,++dma_token};
        *amd_dynamic_pte(s,i)=frame|AMD_PERM(permissions[j])|1;
        s->dynamic[i/DMA_LAB_LEAF_PAGES].used++;
    }
    /* Initialize child PTEs before exposing new table links to hardware. */
    hal_barrier();
    for(unsigned j=0;j<needed;j++){
        unsigned l=missing[j];
        s->mid[(DMA_IOVA>>21)+l]=amd_leaf_link(s->dynamic[l].frame);
    }
    s->allocated+=n;hal_barrier();
    /* A failed fence must not publish handles or release pinned frames. */
    if(!amd_invalidate(&amd0,s->sid,did(s))){amd_global_fail();return 0;}
    for(unsigned j=0;j<n;j++){
        unsigned i=indices[j];
        out[j]=(struct dma_buffer){stage_frames.data[j],DMA_IOVA+i*PAGE,s->slots[i].token};
    }
    return 1;
#else
    (void)d;(void)permissions;(void)out;(void)n;(void)align;(void)boundary;(void)extent;return 0;
#endif
}
int iommu_buffer_alloc_batch(struct pci_device d,const unsigned *permissions,struct dma_buffer *out,unsigned n){
    return buffer_alloc(d,permissions,out,n,1,0,0);
}
int iommu_buffer_alloc_extent(struct pci_device d,const unsigned *permissions,struct dma_buffer *out,unsigned n,unsigned align,unsigned boundary){
    return buffer_alloc(d,permissions,out,n,align,boundary,1);
}
int iommu_buffer_free_batch(struct pci_device d,const struct dma_buffer *b,unsigned n){
#ifdef GHOST_HW_LAB
    if(!b||!n||n>DMA_BATCH_MAX||!active||backend!=2||amd0.bad||smp_ready())return 0;
    struct amd_space *s=space_for(d);
    if(!s||s->revoked||s->fault||iommu_fault_pending(d))return 0;
    unsigned indices[DMA_BATCH_MAX];
    struct iova_occupancy seen={0};
    uintptr_t frames[DMA_BATCH_MAX];
    unsigned release[DMA_LEAVES]={0};
    amd_audit_dynamic(s,0);
    /* Validate every handle before changing any PTE. */
    for(unsigned j=0;j<n;j++){
        if(b[j].iova<DMA_IOVA||b[j].iova>=DMA_IOVA+DMA_SLOTS*PAGE||(b[j].iova&(PAGE-1)))return 0;
        unsigned i=(b[j].iova-DMA_IOVA)/PAGE;
        struct dma_slot *slot=&s->slots[i];
        uint64_t *pte=amd_dynamic_pte(s,i);
        if(iova_used(&seen,i)||!slot->frame||slot->frame!=b[j].cpu||slot->token!=b[j].token||!pte||!*pte)return 0;
        iova_mark(&seen,i);indices[j]=i;frames[j]=slot->frame;
        release[i/DMA_LAB_LEAF_PAGES]++;
    }
    for(unsigned j=0;j<n;j++)*amd_dynamic_pte(s,indices[j])=0;
    /* Remove an empty child link before the domain/PDE invalidation.
     * Do not reuse either payload or page-table frames until completion. */
    for(unsigned l=0;l<DMA_LEAVES;l++)
        if(release[l]&&release[l]==s->dynamic[l].used)s->mid[(DMA_IOVA>>21)+l]=0;
    hal_barrier();
    if(!amd_invalidate(&amd0,s->sid,did(s))){amd_global_fail();return 0;}
    if(!physical_free_batch(frames,n))memory_corruption(MEM_CORRUPT_METADATA);
    for(unsigned j=0;j<n;j++)s->slots[indices[j]]=(struct dma_slot){0};
    for(unsigned l=0;l<DMA_LEAVES;l++)if(release[l]){
        struct dma_leaf *leaf=&s->dynamic[l];
        leaf->used-=release[l];
        if(!leaf->used){
            if(!physical_free(leaf->frame))memory_corruption(MEM_CORRUPT_METADATA);
            leaf->frame=0;
        }
    }
    s->allocated-=n;return 1;
#else
    (void)d;(void)b;(void)n;return 0;
#endif
}
int iommu_buffer_alloc(struct pci_device d,unsigned permissions,struct dma_buffer *out){
    return iommu_buffer_alloc_batch(d,&permissions,out,1);
}
int iommu_buffer_free(struct pci_device d,const struct dma_buffer *b){
    return iommu_buffer_free_batch(d,b,1);
}
int iommu_recovery_allowed(struct pci_device d){
#ifdef GHOST_HW_LAB
    if(!active||backend!=2||amd0.bad||smp_ready()||iommu_fault_pending(d))return 0;
    struct amd_space *s=space_for(d);
    return s&&!s->revoked&&!s->fault&&!s->suspended&&!s->allocated&&!amd_live_leaves(s);
#else
    (void)d;return 0;
#endif
}
int iommu_can_bind(unsigned isolated){
    if(!locked)return 1;
#ifdef GHOST_HW_LAB
    return isolated&&active&&backend==2&&!amd0.bad;
#else
    (void)isolated;return 0;
#endif
}
void iommu_device_stopped(struct pci_device d){
#ifdef GHOST_HW_LAB
    if(active&&backend==2){struct amd_space *s=space_for(d);if(s)(void)amd_revoke(s);}
#else
    (void)d;
#endif
}
unsigned iommu_fault_pending(struct pci_device d){
#ifdef GHOST_HW_LAB
    if(active&&backend==2){amd_drain();struct amd_space *s=space_for(d);return amd0.bad||(s&&s->fault);}
    if(active&&backend==1&&sid_of(d)==requester)return rd32(0x34)&3;
#else
    (void)d;
#endif
    return 0;
}
int iommu_write_fault(struct pci_device d,uintptr_t address){
#ifdef GHOST_HW_LAB
    if(!active)return 0;
    if(backend==2){struct amd_space *s=space_for(d);return s?amd_fault(s,address):0;}
    if(sid_of(d)!=requester)return 0;
    for(unsigned i=0;i<fault_count;i++){
        uint64_t lo=rd64(fault_offset+16*i),hi=rd64(fault_offset+16*i+8);
        if((hi>>63)&&!(hi&(1ULL<<62))&&(hi&65535)==requester&&((hi>>32)&255)==5&&
           (lo&~4095ULL)==(address&~4095ULL))return 1;
    }
#else
    (void)d;(void)address;
#endif
    return 0;
}
void iommu_status(void){
    serial("VT-d single-unit candidate: ");console_number(acpi_dmar_base()!=0);
    serial("\r\nVT-d setup stage: ");console_number(stage);
    serial("\r\nDMA policy locked: ");console_number(locked);
    serial("\r\nVT-d translation active: ");console_number(active&&backend==1);
    serial("\r\nAMD-Vi single-unit candidate: ");console_number(acpi_ivrs_device(65536,0,0)!=0);
    serial("\r\nAMD-Vi translation active: ");console_number(active&&backend==2);
#ifdef GHOST_HW_LAB
    serial("\r\nAMD-Vi commands/events: ");console_number(amd0.commands);serial("/");console_number(amd0.events);
#endif
    serial("\r\nNVMe mapped pages: ");
#ifdef GHOST_HW_LAB
    console_number(backend==2?spaces[0].pages:mapped);
#else
    console_number(mapped);
#endif
    serial("\r\nUSB mapped pages: ");
#ifdef GHOST_HW_LAB
    console_number(spaces[1].pages);
    serial("\r\nAMD-Vi NVMe/USB quarantined: ");console_number(spaces[0].revoked);serial("/");console_number(spaces[1].revoked);
    serial("\r\nAMD-Vi global fault: ");console_number(amd0.bad);
    serial("\r\nAMD-Vi NVMe/USB mapping changes: ");console_number(spaces[0].changes);serial("/");console_number(spaces[1].changes);
    serial("\r\nAMD-Vi dynamic pages per domain: ");console_number(DMA_SLOTS);
    serial("\r\nAMD-Vi dynamic leaves per domain: ");console_number(DMA_LEAVES);
    serial("\r\nAMD-Vi NVMe/USB allocated DMA frames: ");console_number(spaces[0].allocated);serial("/");console_number(spaces[1].allocated);
    serial("\r\nAMD-Vi NVMe/USB allocated DMA table pages: ");console_number(amd_live_leaves(&spaces[0]));serial("/");console_number(amd_live_leaves(&spaces[1]));
#else
    console_number(0);
#endif
    serial("\r\nPhysical DMA driver activation: blocked pending qualification\r\n");
}

