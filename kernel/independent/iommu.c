#include "iommu.h"
#include "acpi.h"
#include "paging.h"
#include "layout.h"
#include "hal.h"
#include "console.h"
#include "smp.h"
#define PAGE 4096u
#define LIMIT 2000000u
static unsigned locked,active,mapped,stage;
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
#endif
unsigned iommu_locked(void){return locked;}
unsigned iommu_active(void){return active;}
int iommu_nvme_domain(struct pci_device dev,const struct dma_page *pages,unsigned n){
#ifdef GHOST_HW_LAB
    if(locked||!pci_is_kvm()||smp_ready()||pci_bound_count()||dev.bus||dev.slot>=32||dev.fn>=8||!pages||n!=5)return 0;
    stage=1;
    uint64_t base=acpi_dmar_device((dev.slot<<3)|dev.fn);
    if(!base)return 0;
    /* No translation takeover from firmware, no physical or scalable
     * mode, no queued/interrupt remapping, no required write-buffer flush. */
    regs=paging_iommu_mmio(base);if(!regs)return 0;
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
    locked=1; /* Never allow another binding after a partial activation. */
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
unsigned iommu_fault_pending(void){
#ifdef GHOST_HW_LAB
    if(active)return rd32(0x34)&3;
#endif
    return 0;
}
int iommu_write_fault(uintptr_t address){
#ifdef GHOST_HW_LAB
    if(!active)return 0;
    for(unsigned i=0;i<fault_count;i++){
        uint64_t lo=rd64(fault_offset+16*i),hi=rd64(fault_offset+16*i+8);
        if((hi>>63)&&!(hi&(1ULL<<62))&&(hi&65535)==requester&&((hi>>32)&255)==5&&
           (lo&~4095ULL)==(address&~4095ULL))return 1;
    }
#else
    (void)address;
#endif
    return 0;
}
void iommu_status(void){
    serial("VT-d single-unit candidate: ");console_number(acpi_dmar_base()!=0);
    serial("\r\nVT-d setup stage: ");console_number(stage);
    serial("\r\nDMA policy locked: ");console_number(locked);
    serial("\r\nVT-d translation active: ");console_number(active);
    serial("\r\nNVMe mapped pages: ");console_number(mapped);
    serial("\r\nPhysical DMA driver activation: blocked pending qualification\r\n");
}

