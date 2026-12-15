#include "iommu.h"
#include "acpi.h"
#include "paging.h"
#include "layout.h"
#include "hal.h"
#include "console.h"
#include "smp.h"
#define PAGE 4096u
#define LIMIT 2000000u
static unsigned locked,active,mapped,stage,backend,usb_domain;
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
 * every unassigned requester. Never use this small table on real PCI. */
#define AMD_PERM(n) ((uint64_t)(n)<<61)
#define AMD_CMD_HEAD 0x2000
#define AMD_CMD_TAIL 0x2008
#define AMD_EVT_HEAD 0x2010
#define AMD_EVT_TAIL 0x2018
#define AMD_STATUS 0x2020
static uint64_t amd_dte[256][4] __attribute__((aligned(PAGE)));
static uint64_t amd_cmd[256][2] __attribute__((aligned(PAGE)));
static volatile uint64_t amd_evt[256][2] __attribute__((aligned(PAGE)));
static volatile uint64_t amd_completion __attribute__((aligned(PAGE)));
static unsigned amd_tail,amd_head,amd_commands,amd_events,amd_revoked;
static uint64_t amd_cookie;
static int amd_enqueue(uint64_t first,uint64_t second){
    unsigned next=(amd_tail+16)&4095;
    if(rd64(AMD_CMD_HEAD)==next)return 0;
    amd_cmd[amd_tail/16][0]=first;amd_cmd[amd_tail/16][1]=second;
    hal_barrier();amd_tail=next;wr64(AMD_CMD_TAIL,amd_tail);amd_commands++;return 1;
}
static int amd_fence(void){
    uint64_t cookie=++amd_cookie;
    if(!amd_enqueue((1ULL<<60)|kernel_phys(&amd_completion)|1,cookie))return 0;
    for(unsigned i=0;i<LIMIT;i++){
        if(amd_completion==cookie&&rd64(AMD_CMD_HEAD)==amd_tail)return 1;
        __asm__ volatile("pause");
    }
    return 0;
}
static int amd_invalidate(unsigned sid){
    /* Invalidate the DTE, domain 1 translations, then wait for a
     * hardware-written completion token (not merely command submission). */
    return amd_enqueue((2ULL<<60)|sid,0)&&
           amd_enqueue((3ULL<<60)|(1ULL<<32),0x7ffffffffffff003ULL)&&amd_fence();
}
static int amd_map(const struct dma_page *p){
    uintptr_t addr=kernel_phys(p->base);
    if(!p->base||addr<0x100000||addr>=0x1000000||(addr&4095)||!p->permissions||p->permissions>3)return 0;
    unsigned i=addr>>21,j=(addr>>12)&511;
    if(leaf[i][j])return 0;
    l2[i]=kernel_phys(leaf[i])|AMD_PERM(3)|(1ULL<<9)|1;
    leaf[i][j]=addr|AMD_PERM(p->permissions)|1;mapped++;
    return 1;
}
static int amd_domain(struct pci_device dev,const struct dma_page *pages,unsigned n){
    unsigned unit,cap;
    uint64_t base=acpi_ivrs_device((dev.slot<<3)|dev.fn,&unit,&cap);
    if(!base||!pci_bus_zero_only())return 0;
    struct pci_device ivhd={0,(uint8_t)(unit>>3),(uint8_t)(unit&7)};
    /* AMD IOMMU PCI capability, not just a firmware-provided address. */
    uint32_t id=pci_read(ivhd,0),c=pci_read(ivhd,cap);
    if(id!=0x14191022u||(c&255)!=0x0f||((c>>16)&7)!=3)return 0;
    uint64_t bar=((uint64_t)pci_read(ivhd,cap+8)<<32)|(pci_read(ivhd,cap+4)&~0x3fffULL);
    if(bar!=base)return 0;
    regs=paging_iommu_mmio(base,4);if(!regs)return 0;
    stage=2;
    if(rd64(0x18)&((1ULL<<12)|5)||rd64(AMD_STATUS)&24||rd64(0x20)&1)return 0;
    locked=1;backend=2;stage=3;
    requester=(dev.slot<<3)|dev.fn;
    for(unsigned i=0;i<n;i++)if(!amd_map(&pages[i]))return 0;
    for(unsigned i=0;i<256;i++)amd_dte[i][0]=1; /* V=1 TV=0 */
    l3[0]=kernel_phys(l2)|AMD_PERM(3)|(2ULL<<9)|1;
    amd_dte[requester][0]=kernel_phys(l3)|AMD_PERM(3)|(3ULL<<9)|3;
    amd_dte[requester][1]=1;
    hal_barrier();
    wr64(0x00,kernel_phys(amd_dte)|1); /* two 4KiB pages */
    wr64(0x08,kernel_phys(amd_cmd)|(8ULL<<56)); /* 256 16-byte entries */
    wr64(0x10,kernel_phys(amd_evt)|(8ULL<<56));
    wr64(AMD_CMD_HEAD,0);wr64(AMD_CMD_TAIL,0);
    wr64(AMD_EVT_HEAD,0);wr64(AMD_EVT_TAIL,0);wr64(AMD_STATUS,7);
    stage=4;wr64(0x18,(1ULL<<12)|5);
    if(!wait32(AMD_STATUS,24,24)||!(rd64(0x18)&1))return 0;
    stage=5;
    for(unsigned i=0;i<256;i++)if(!amd_enqueue((2ULL<<60)|i,0))return 0;
    if(!amd_invalidate(requester)||rd64(AMD_EVT_TAIL))return 0;
    stage=8;active=1;return 1;
}
static int amd_revoke(void){
    if(amd_revoked)return amd_revoked==1;
    amd_dte[requester][0]=1;amd_dte[requester][1]=0;hal_barrier();
    amd_revoked=amd_invalidate(requester)?1:2;
    return amd_revoked==1;
}
static int amd_fault(uintptr_t address){
    uint64_t tail=rd64(AMD_EVT_TAIL);
    int match=0,zero_address=0,valid=tail<PAGE&&!(tail&15)&&!(rd64(AMD_STATUS)&1);
    if(valid){
        hal_barrier();
        for(unsigned count=0;amd_head!=tail&&count<256;count++){
            uint64_t first=amd_evt[amd_head/16][0],addr=amd_evt[amd_head/16][1];
            if((first>>60)==2&&(first&65535)==requester){
                if((addr&~4095ULL)==(address&~4095ULL))match=1;
                if(!addr)zero_address=1;
            }
            amd_head=(amd_head+16)&4095;amd_events++;
        }
        wr64(AMD_EVT_HEAD,amd_head);
    }
    /* Quarantine even on malformed log/overflow. V=1 TV=0 denies
     * subsequent translation. The device has already stopped. */
    int inv=amd_revoke();
    if(!valid||!inv)return 0;
    if(match)return 1;
    if(zero_address){
        serial("AMD-Vi event address unavailable; lab trace required for exact match: ");
        console_number(address);serial("\r\n");return 2;
    }
    return 0;
}
#endif
unsigned iommu_locked(void){return locked;}
unsigned iommu_active(void){return active;}
int iommu_nvme_domain(struct pci_device dev,const struct dma_page *pages,unsigned n){
#ifdef GHOST_HW_LAB
    if(locked||!pci_is_kvm()||smp_ready()||pci_bound_count()||dev.bus||dev.slot>=32||dev.fn>=8||!pages||n!=5)return 0;
    stage=1;
    uint64_t base=acpi_dmar_device((dev.slot<<3)|dev.fn);
    if(!base)return amd_domain(dev,pages,n);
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
    if(locked||!pci_is_kvm()||smp_ready()||pci_bound_count()||dev.bus||dev.slot>=32||dev.fn>=8||!pages||n<4||n>64)return 0;
    usb_domain=1;stage=1;
    return amd_domain(dev,pages,n);
#else
    (void)dev;(void)pages;(void)n;return 0;
#endif
}
void iommu_device_stopped(void){
#ifdef GHOST_HW_LAB
    if(active&&backend==2)(void)amd_revoke();
#endif
}
unsigned iommu_fault_pending(void){
#ifdef GHOST_HW_LAB
    if(active&&backend==2)return rd64(AMD_EVT_TAIL)!=amd_head||(rd64(AMD_STATUS)&1);
    if(active)return rd32(0x34)&3;
#endif
    return 0;
}
int iommu_write_fault(uintptr_t address){
#ifdef GHOST_HW_LAB
    if(!active)return 0;
    if(backend==2)return amd_fault(address);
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
    serial("\r\nVT-d translation active: ");console_number(active&&backend==1);
    serial("\r\nAMD-Vi single-unit candidate: ");console_number(acpi_ivrs_device(65536,0,0)!=0);
    serial("\r\nAMD-Vi translation active: ");console_number(active&&backend==2);
#ifdef GHOST_HW_LAB
    serial("\r\nAMD-Vi commands/events: ");console_number(amd_commands);serial("/");console_number(amd_events);
#endif
    serial("\r\nNVMe mapped pages: ");console_number(usb_domain?0:mapped);
    serial("\r\nUSB mapped pages: ");console_number(usb_domain?mapped:0);
    serial("\r\nPhysical DMA driver activation: blocked pending qualification\r\n");
}

