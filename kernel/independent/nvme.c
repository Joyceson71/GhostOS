#include "storage.h"
#include "pci.h"
#include "paging.h"
#include "hal.h"
#include "layout.h"
#include "timer.h"
#include "iommu.h"
#include "console.h"
#include "memory.h"
#define N 16u
#define LIMIT 8000000u
struct cmd {uint32_t d[16];};
struct cpl {uint32_t result,reserved;uint16_t sqhead,sqid,cid,status;};
struct queue {
    struct cmd sq[N] __attribute__((aligned(4096)));
    struct cpl cq[N] __attribute__((aligned(4096)));
    unsigned tail __attribute__((aligned(4096)));
    unsigned head,phase,id;
};
static struct queue admin,io;
static uint8_t data[4096] __attribute__((aligned(4096)));
static uintptr_t mmio;
static unsigned span,stride,ready,cid,readonly,lab_only,attempted,claimed;
static uint64_t timeout_ns;
#ifdef GHOST_HW_LAB
static uint8_t forbidden[4096] __attribute__((aligned(4096)));
/* BSP-only lab metadata, not on the scheduler stack. */
static struct dma_buffer alloc_test_buffers[DMA_LAB_SLOTS];
#endif
static unsigned isolated;
#ifdef GHOST_HW_LAB
static unsigned recovered;
#endif
static uint64_t sectors;
static struct pci_device dev;
static uint16_t old;
static uint32_t rd(unsigned o){return *(volatile uint32_t *)(mmio+o);}
static void wr(unsigned o,uint32_t v){*(volatile uint32_t *)(mmio+o)=v;}
static void wr64(unsigned o,uint64_t v){wr(o,(uint32_t)v);wr(o+4,(uint32_t)(v>>32));}
static int wait(unsigned want){
    uint64_t start=timer_clock_ns();
    for(unsigned i=0;i< (timeout_ns?500000000u:LIMIT);i++){
        uint32_t s=rd(0x1c);if(s==UINT32_MAX||(s&2))return 0;if((s&1)==want)return 1;
        if(timeout_ns&&timer_clock_ns()-start>=timeout_ns)return 0;
        __asm__ volatile("pause");
    }return 0;
}
static int fail(void){
    ready=0;sectors=0;
    if(mmio&&claimed){wr(0x14,0);(void)wait(0);}
    pci_command(dev,claimed?old&~4u:old);
    if(isolated)iommu_device_stopped(dev);
    return 0;
}
static void qinit(struct queue *q,unsigned id){q->phase=1;q->id=id;}
static int submit(struct queue *q,struct cmd c){
    if(isolated&&iommu_fault_pending(dev))return fail();
    unsigned id=++cid&65535;
    c.d[0]|=id<<16;q->sq[q->tail]=c;
    hal_barrier();q->tail=(q->tail+1)%N;wr(0x1000+2*q->id*stride,q->tail);
    volatile struct cpl *e=&q->cq[q->head];
    uint64_t start=timer_clock_ns();
    for(unsigned i=0;i<(timeout_ns?500000000u:LIMIT);i++){
        if((e->status&1)==q->phase){
            hal_barrier();
            if(isolated&&iommu_fault_pending(dev))return fail();
            if(e->cid!=id||e->sqid!=q->id||e->sqhead!=q->tail||(e->status>>1)&0x7ff)return fail();
            if(++q->head==N){q->head=0;q->phase^=1;}
            wr(0x1000+(2*q->id+1)*stride,q->head);
            if(isolated&&iommu_fault_pending(dev))return fail();
            return 1;
        }
        if(iommu_fault_pending(dev))break;
        if((rd(0x1c)&2)||(timeout_ns&&timer_clock_ns()-start>=timeout_ns))break;
        __asm__ volatile("pause");
    }
    return fail();
}
static int identify(unsigned ns,unsigned cns){
    struct cmd c={0};c.d[0]=6;c.d[1]=ns;c.d[6]=(uint32_t)kernel_phys(data);c.d[10]=cns;
    return submit(&admin,c);
}
static uint64_t le64(const uint8_t *p){uint64_t v=0;for(unsigned i=0;i<8;i++)v|=(uint64_t)p[i]<<(i*8);return v;}
/* Controller must be stopped; queue memory can now be reinitialized. */
static int start_controller(void){
    ready=0;
    pci_command(dev,(old|6u|0x400u)&~1u);
    admin=(struct queue){0};io=(struct queue){0};cid=0;
    qinit(&admin,0);qinit(&io,1);
    wr(0x24,((N-1)<<16)|(N-1));wr64(0x28,kernel_phys(admin.sq));wr64(0x30,kernel_phys(admin.cq));
    wr(0x14,1|(6u<<16)|(4u<<20));if(!wait(1))return 0;
    if(!identify(0,1))return 0;
    /* Only namespace 1, conventional 512-byte LBA format, no metadata/PI. */
    if(!identify(1,0))return 0;
    sectors=le64(data);readonly=lab_only||(data[99]&1u);
    unsigned f=data[26]&15;
    if(!sectors||f>data[25]||(data[26]&0xf0)||data[29]||data[128+4*f]||data[129+4*f]||data[130+4*f]!=9)return 0;
    struct cmd c={0};
    c.d[0]=5;c.d[6]=(uint32_t)kernel_phys(io.cq);c.d[10]=((N-1)<<16)|1;c.d[11]=1;
    if(!submit(&admin,c))return 0;
    c=(struct cmd){0};c.d[0]=1;c.d[6]=(uint32_t)kernel_phys(io.sq);c.d[10]=((N-1)<<16)|1;c.d[11]=(1u<<16)|1;
    if(!submit(&admin,c))return 0;
    ready=1;return 1;
}
static int probe(struct pci_device d){
    dev=d;old=(uint16_t)pci_read(d,4);
    if((pci_read(d,8)>>8)!=0x010802)return -1;
    uint32_t lo=pci_read(d,0x10),hi=pci_read(d,0x14);
    if((lo&7)!=4)return -1;
    pci_command(d,old&~7u);pci_write(d,0x10,~0u);pci_write(d,0x14,~0u);
    uint64_t mask=((uint64_t)pci_read(d,0x14)<<32)|(pci_read(d,0x10)&~15u);
    pci_write(d,0x10,lo);pci_write(d,0x14,hi);
    uint64_t size=~mask+1,base=((uint64_t)hi<<32)|(lo&~15u);
    if(size<8192||size>0x200000||(size&(size-1))||(base&(size-1))){pci_command(d,old);return -1;}
    span=(unsigned)size;mmio=paging_storage_mmio(0,base,size);if(!mmio){pci_command(d,old);return -1;}
    pci_command(d,(old|2u|0x400u)&~5u);
    uint32_t cap=rd(0),caphi=rd(4);
    stride=4u<<(caphi&15);
    if((cap&65535)<N-1||!(caphi&(1u<<5))||((caphi>>16)&15)||stride>(span-0x1004)/3)goto bad;
    if(lab_only&&timer_clock_hz()){
        timeout_ns=((uint64_t)(cap>>24)+1)*500000000ULL;
        if(timeout_ns>30000000000ULL)goto bad;
    }
    claimed=1;
    wr(0x0c,~0u);wr(0x14,0);if(!wait(0))goto bad;
    if(isolated){
        const struct dma_page pages[]={{admin.sq,1},{admin.cq,2},{io.sq,1},{io.cq,2},{data,3}};
        if(!iommu_nvme_domain(d,pages,5))goto bad;
    }
    if(!start_controller())goto bad;
    return 1;
bad:fail();return -1;
}
static const struct pci_driver driver={0x1b36,0x0010,probe};
int nvme_init(void){if(attempted)return 0;attempted=1;return pci_bind(&driver);}
int nvme_lab_init(unsigned use_iommu){
#ifdef GHOST_HW_LAB
    if(attempted||!pci_is_kvm()||use_iommu>1)return -1;
    if(!iommu_can_bind(use_iommu))return -1;
    attempted=lab_only=1;isolated=use_iommu;
    return isolated?pci_bind_isolated(&driver):pci_bind(&driver);
#else
    (void)use_iommu;return -1;
#endif
}
uint64_t nvme_capacity(void){return ready?sectors:0;}
#ifdef GHOST_HW_LAB
/* One bounded recovery attempt for an already stopped, read-only
 * controller, at a synchronous I/O boundary. Never recover a DMA
 * violation, unknown state, pending request, or writable root. */
static int recover_stopped(void){
    if(!lab_only||!isolated||!readonly||recovered||!iommu_recovery_allowed(dev)||
       (rd(0x14)&1)||(rd(0x1c)&3))return 0;
    recovered=1;
    uint64_t expected=sectors;
    if(!start_controller()||sectors!=expected){fail();return 0;}
    serial("NVMe: stopped controller recovered within existing DMA domain\r\n");
    return 1;
}
#endif
/* One aligned PRP page, up to eight 512-byte LBAs. Only the
 * explicitly selected and validated GhostFS backend calls writes. */
static int transfer(unsigned op,uint64_t lba,unsigned count,uint8_t *out,const uint8_t *in){
    if(!ready||!count||count>8||lba>=sectors||count>sectors-lba)return 0;
#ifdef GHOST_HW_LAB
    if(lab_only&&isolated&&(!(rd(0x14)&1)||!(rd(0x1c)&1))){
        if(op!=2||!recover_stopped())return fail();
    }
#endif
    if(op==1){if(readonly||!in)return 0;for(unsigned i=0;i<count*512;i++)data[i]=in[i];}
    else if(op!=2||!out)return 0;
    struct cmd c={0};c.d[0]=op;c.d[1]=1;c.d[6]=(uint32_t)kernel_phys(data);
    c.d[10]=(uint32_t)lba;c.d[11]=(uint32_t)(lba>>32);c.d[12]=count-1;
    if(!submit(&io,c))return 0;
    if(op==2)for(unsigned i=0;i<count*512;i++)out[i]=data[i];
    return 1;
}
int nvme_read(uint64_t lba,uint8_t *out){return transfer(2,lba,1,out,0);}
int nvme_read_many(uint64_t lba,unsigned count,uint8_t *out){return transfer(2,lba,count,out,0);}
int nvme_write_many(uint64_t lba,unsigned count,const uint8_t *in){return transfer(1,lba,count,0,in);}
int nvme_writable(void){return ready&&!readonly;}
int nvme_flush(void){
    if(!nvme_writable())return 0;
    struct cmd c={0};c.d[1]=1;return submit(&io,c);
}

int nvme_dma_fault_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||!iommu_active()||iommu_fault_pending(dev))return -1;
    for(unsigned i=0;i<sizeof forbidden;i++)forbidden[i]=0xa5;
    struct cmd c={0};c.d[0]=2;c.d[1]=1;c.d[6]=(uint32_t)kernel_phys(forbidden);
    int ok=submit(&io,c);
    if(ok){serial("NVMe fault test: unexpected successful completion\r\n");fail();return -1;}
    int fault=iommu_write_fault(dev,kernel_phys(forbidden));
    if(!fault){serial("NVMe fault test: event not verified\r\n");return -1;}
    for(unsigned i=0;i<sizeof forbidden;i++)if(forbidden[i]!=0xa5){serial("NVMe fault test: sentinel changed\r\n");return -1;}
    if(ready||(pci_read(dev,4)&4)){serial("NVMe fault test: quarantine incomplete\r\n");return -1;}
    if(fault==2){serial("DMA denied; sentinel intact; device quarantined; exact event address unverified\r\n");return -95;}
    serial("DMA denied; sentinel intact; device quarantined\r\n");return 0;
#else
    return -1;
#endif
}

int nvme_dma_map_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||iommu_fault_pending(dev))return -1;
    /* Synchronous queue: no request outstanding at shell boundary. */
    if(!iommu_suspend_page(dev,data)){if(iommu_fault_pending(dev))fail();return -1;}
    if(iommu_suspend_page(dev,data)||iommu_resume_page(dev,forbidden)||!iommu_resume_page(dev,data)){
        fail();return -1;
    }
    uint8_t sample[512];return nvme_read(0,sample)?0:-1;
#else
    return -1;
#endif
}

int nvme_dma_alloc_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||iommu_fault_pending(dev))return -1;
    unsigned before=physical_available();
    struct dma_buffer *b=alloc_test_buffers;
    struct dma_buffer extra={0},stale;
    uint8_t reference[512];
    if(!nvme_read(0,reference))return -1;
    unsigned n=0;int ok=1;
    for(;n<DMA_LAB_SLOTS;n++){
        if(!iommu_buffer_alloc(dev,2,&b[n])){ok=0;break;}
        if(physical_available()!=before-(n+1)-(n/DMA_LAB_LEAF_PAGES+1))ok=0;
        uint8_t *p=(uint8_t *)b[n].cpu;
        for(unsigned j=0;j<4096;j++)if(p[j])ok=0;
        struct cmd c={0};c.d[0]=2;c.d[1]=1;c.d[6]=(uint32_t)b[n].iova;
        if(!submit(&io,c))return -1;
        for(unsigned j=0;j<512;j++)if(p[j]!=reference[j])ok=0;
        for(unsigned j=512;j<4096;j++)if(p[j])ok=0;
    }
    if(n!=DMA_LAB_SLOTS||iommu_buffer_alloc(dev,2,&extra)||physical_available()!=before-DMA_LAB_SLOTS-DMA_LAB_LEAVES)ok=0;
    if(extra.cpu&&!iommu_buffer_free(dev,&extra))return -1;
    if(n==DMA_LAB_SLOTS&&ok){
        /* Free four adjacent IOVAs straddling the two hardware leaf
         * tables. A 2 MiB boundary forbids this only available extent;
         * the unrestricted request must succeed across both leaves. */
        const unsigned cut=DMA_LAB_LEAF_PAGES-2;
        struct dma_buffer stale_cross[4],cross[4],unchanged[4]={{0}};
        unsigned perms[4]={2,2,2,2};
        for(unsigned j=0;j<4;j++){
            stale_cross[j]=b[cut+j];
            unchanged[j].token=123+j;
        }
        if(!iommu_buffer_free_batch(dev,stale_cross,4))return -1;
        if(iommu_buffer_alloc_extent(dev,perms,unchanged,4,1,DMA_LAB_LEAF_PAGES))return -1;
        for(unsigned j=0;j<4;j++)if(unchanged[j].cpu||unchanged[j].iova||unchanged[j].token!=123+j)ok=0;
        if(physical_available()!=before-DMA_LAB_SLOTS-DMA_LAB_LEAVES+4)ok=0;
        if(!iommu_buffer_alloc_extent(dev,perms,cross,4,1,0))return -1;
        if(iommu_buffer_free_batch(dev,stale_cross,4))return -1;
        for(unsigned j=0;j<4;j++){
            b[cut+j]=cross[j];
            if(cross[j].iova!=stale_cross[j].iova||cross[j].token==stale_cross[j].token)ok=0;
            uint8_t *p=(uint8_t *)cross[j].cpu;
            for(unsigned k=0;k<4096;k++)if(p[k])ok=0;
            struct cmd c={0};c.d[0]=2;c.d[1]=1;c.d[6]=(uint32_t)cross[j].iova;
            if(!submit(&io,c))return -1;
            for(unsigned k=0;k<512;k++)if(p[k]!=reference[k])ok=0;
            for(unsigned k=512;k<4096;k++)if(p[k])ok=0;
        }
        if(physical_available()!=before-DMA_LAB_SLOTS-DMA_LAB_LEAVES)ok=0;
        if(ok)serial("DMA cross-leaf extent: boundary rejection, four verified reads, stale handle rejection and frame accounting PASS\r\n");
    }
    if(n>32){
        /* Verify that a duplicate high-index handle cannot partially release
         * a batch. All valid handles remain owned after rejection. */
        struct dma_buffer duplicate[2]={b[n-1],b[n-1]};
        if(iommu_buffer_free_batch(dev,duplicate,2)||physical_available()!=before-n-(n+DMA_LAB_LEAF_PAGES-1)/DMA_LAB_LEAF_PAGES)ok=0;
    }
    if(n){
        stale=b[n-1];struct dma_buffer fake=stale;fake.token^=1;
        if(iommu_buffer_free(dev,&fake))ok=0;
        if(!iommu_buffer_free(dev,&b[--n])||iommu_buffer_free(dev,&stale))return -1;
        if(!iommu_buffer_alloc(dev,2,&extra))return -1;
        if(extra.iova!=stale.iova||extra.token==stale.token||iommu_buffer_free(dev,&stale))ok=0;
        for(unsigned j=0;j<4096;j++)if(((uint8_t *)extra.cpu)[j])ok=0;
        if(!iommu_buffer_free(dev,&extra))return -1;
    }
    while(n){
        if(!iommu_buffer_free(dev,&b[--n]))return -1;
        if(physical_available()!=before-n-(n+DMA_LAB_LEAF_PAGES-1)/DMA_LAB_LEAF_PAGES)ok=0;
    }
    if(physical_available()!=before||!memory_audit())ok=0;
    if(ok){
        /* Keep only a single high-leaf mapping live while the lower
         * leaf is reclaimed, then attach the low leaf again. */
        struct dma_buffer low,high,again;
        unsigned perm=2;
        if(!iommu_buffer_alloc(dev,2,&low))return -1;
        if(physical_available()!=before-2)ok=0;
        if(!iommu_buffer_alloc_extent(dev,&perm,&high,1,DMA_LAB_LEAF_PAGES,0))return -1;
        if(high.iova!=low.iova+DMA_LAB_LEAF_PAGES*4096u||physical_available()!=before-4)ok=0;
        if(!iommu_buffer_free(dev,&low))return -1;
        if(physical_available()!=before-2)ok=0;
        struct cmd c={0};c.d[0]=2;c.d[1]=1;c.d[6]=(uint32_t)high.iova;
        if(!submit(&io,c))return -1;
        for(unsigned j=0;j<512;j++)if(((const uint8_t *)high.cpu)[j]!=reference[j])ok=0;
        if(!iommu_buffer_alloc(dev,2,&again))return -1;
        if(again.iova!=low.iova||again.token==low.token||physical_available()!=before-4)ok=0;
        if(iommu_buffer_free(dev,&low))return -1;
        if(!iommu_buffer_free(dev,&high)||physical_available()!=before-2)ok=0;
        if(!iommu_buffer_free(dev,&again)||physical_available()!=before||!memory_audit())ok=0;
        if(ok)serial("DMA sparse leaves: lazy allocation, empty-leaf reclamation, surviving high-leaf read and reuse PASS\r\n");
    }
    if(ok)serial("DMA allocator: 1024 real reads, exhaustion, stale handle rejection and exact frame accounting PASS\r\n");
    return ok?0:-1;
#else
    return -1;
#endif
}

int nvme_recovery_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!readonly||!lab_only||!isolated||recovered||!iommu_recovery_allowed(dev))return -1;
    uint8_t before[512],after[512];
    if(!nvme_read(0,before))return -1;
    wr(0x14,0);if(!wait(0)){fail();return -1;}
    if(!nvme_read(0,after)||!recovered)return -1;
    for(unsigned i=0;i<512;i++)if(before[i]!=after[i])return -1;
    return 0;
#else
    return -1;
#endif
}

int nvme_dma_scatter_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||!readonly||sectors<24||iommu_fault_pending(dev))return -1;
    unsigned before=physical_available();
    struct dma_buffer filler[8],holes[4],b[4],bad[4];
    unsigned perm[8]={3,3,3,3,3,3,3,3};
    int ok=1;
    if(!iommu_buffer_alloc_batch(dev,perm,filler,8))return -1;
    for(unsigned i=0;i<4;i++)holes[i]=filler[2*i];
    if(!iommu_buffer_free_batch(dev,holes,4))return -1;
    unsigned direction[4]={2,2,2,1};
    if(!iommu_buffer_alloc_batch(dev,direction,b,4))return -1;
    for(unsigned i=0;i<4;i++){
        if(b[i].iova!=holes[i].iova||b[i].token==holes[i].token)ok=0;
        bad[i]=b[i];
    }
    bad[2].token^=1;
    if(iommu_buffer_free_batch(dev,bad,4))return -1;
    bad[2]=bad[1];
    if(iommu_buffer_free_batch(dev,bad,4)||iommu_buffer_free_batch(dev,holes,4))return -1;
    unsigned invalid[2]={2,0};
    struct dma_buffer untouched[2]={{0,0,123},{0,0,456}};
    if(iommu_buffer_alloc_batch(dev,invalid,untouched,2)||untouched[0].token!=123||untouched[1].token!=456)ok=0;
    if(physical_available()!=before-9)ok=0;
    /* PRP1 addresses the first data page. PRP2 points to a separate
     * read-only PRP list holding the remaining, nonadjacent IOVAs. */
    uint64_t *list=(uint64_t *)b[3].cpu;
    list[0]=b[1].iova;list[1]=b[2].iova;
    struct cmd c={0};c.d[0]=2;c.d[1]=1;c.d[6]=(uint32_t)b[0].iova;
    c.d[8]=(uint32_t)b[3].iova;c.d[12]=23;
    if(!submit(&io,c))return -1;
    uint8_t sample[512];
    for(unsigned i=0;i<24;i++){
        if(!nvme_read(i,sample))return -1;
        const uint8_t *p=(const uint8_t *)b[i/8].cpu+(i%8)*512;
        for(unsigned j=0;j<512;j++)if(p[j]!=sample[j])ok=0;
    }
    if(!iommu_buffer_free_batch(dev,b,4))return -1;
    for(unsigned i=0;i<4;i++)holes[i]=filler[2*i+1];
    if(!iommu_buffer_free_batch(dev,holes,4))return -1;
    if(physical_available()!=before||!memory_audit())ok=0;
    if(ok)serial("DMA scatter: 12 KiB PRP read across three nonadjacent IOVAs; batch rollback and frame accounting PASS\r\n");
    if(!ok)return -1;
    struct dma_buffer prefix[3],extent[4],untouched_extent[1]={{0,0,789}};
    unsigned read_perms[4]={2,2,2,2};
    if(!iommu_buffer_alloc_batch(dev,read_perms,prefix,3))return -1;
    if(iommu_buffer_alloc_extent(dev,read_perms,untouched_extent,1,3,0)||untouched_extent[0].token!=789)ok=0;
    if(!iommu_buffer_alloc_extent(dev,read_perms,extent,4,8,16))return -1;
    if((extent[0].iova/4096)%8||extent[0].iova/65536!=extent[3].iova/65536)ok=0;
    for(unsigned i=0;i<4;i++){
        if(extent[i].iova!=extent[0].iova+i*4096)ok=0;
        struct cmd read_cmd={0};read_cmd.d[0]=2;read_cmd.d[1]=1;read_cmd.d[6]=(uint32_t)extent[i].iova;
        if(!submit(&io,read_cmd))return -1;
        if(!nvme_read(0,sample))return -1;
        for(unsigned j=0;j<512;j++)if(((uint8_t *)extent[i].cpu)[j]!=sample[j])ok=0;
    }
    if(!iommu_buffer_free_batch(dev,extent,4)||!iommu_buffer_free_batch(dev,prefix,3))return -1;
    if(physical_available()!=before||!memory_audit())ok=0;
    if(ok)serial("DMA extent: aligned contiguous IOVA reservation, four reads and exact frame accounting PASS\r\n");
    return ok?0:-1;
#else
    return -1;
#endif
}
