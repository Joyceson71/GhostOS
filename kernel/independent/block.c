#include "block.h"
#include "pci.h"
#include "hal.h"
#include "layout.h"
#include <stddef.h>
#define MAXQ 256
struct desc {uint64_t addr;uint32_t len;uint16_t flags,next;};
struct used_elem {uint32_t id,len;};
struct request {uint32_t type,reserved;uint64_t sector;};
_Static_assert(sizeof(struct desc)==16,"descriptor layout");
static uint8_t ring[12288] __attribute__((aligned(4096)));
static struct request req;
#define BATCH_SECTORS 32u
static uint8_t bounce[BATCH_SECTORS*512] __attribute__((aligned(4096)));
static volatile uint8_t status;
static struct pci_device dev;
static uint16_t io,qsize,avail_index,used_index,old_command;
static volatile uint16_t *avail,*used;
static uint64_t sectors;
static unsigned ready,writable;
static void out8(unsigned off,uint8_t v){hal_out8((uint16_t)(io+off),v);}
static void out16(unsigned off,uint16_t v){hal_out16((uint16_t)(io+off),v);}
static void out32(unsigned off,uint32_t v){hal_out32((uint16_t)(io+off),v);}
static uint8_t in8(unsigned off){return hal_in8((uint16_t)(io+off));}
static uint16_t in16(unsigned off){return hal_in16((uint16_t)(io+off));}
static uint32_t in32(unsigned off){return hal_in32((uint16_t)(io+off));}
static void barrier(void){hal_barrier();}
static int fail(void){
    ready=0;writable=0;
    out8(18,0x80);
    pci_command(dev,old_command&~4u);
    return 0;
}
static int probe(struct pci_device device){
    dev=device;
    uint32_t bar=pci_read(dev,0x10);
    if(!(bar&1)||!(bar&~3u)||(bar&~3u)>0xffc0)return -1;
    io=(uint16_t)(bar&~3u);
    old_command=(uint16_t)pci_read(dev,4);
    pci_command(dev,old_command|5u);
    out8(18,0);
    if(in8(18)!=0){fail();return -1;}
    out8(18,1);out8(18,3);
    uint32_t features=in32(0);
    writable=!(features&(1u<<5))&&!!(features&(1u<<9));
    out32(4,features&((1u<<5)|(1u<<9)));
    out16(14,0);qsize=in16(12);
    if(qsize<3||qsize>MAXQ||(qsize&(qsize-1))||in32(8)){fail();return -1;}
    for(unsigned i=0;i<sizeof ring;i++)ring[i]=0;
    avail=(volatile uint16_t *)(ring+16*qsize);
    unsigned used_off=(16*qsize+6+2*qsize+4095)&~4095u;
    used=(volatile uint16_t *)(ring+used_off);
    out32(8,(uint32_t)(kernel_phys(ring)>>12));
    sectors=((uint64_t)in32(24)<<32)|in32(20);
    out8(18,7);
    if((in8(18)&7)!=7||!sectors){fail();return -1;}
    ready=1;return 1;
}
static const struct pci_driver driver={0x1af4,0x1001,probe};
int block_init(void){return pci_bind(&driver);}
unsigned block_pci_count(void){return pci_count();}
uint64_t block_capacity(void){return ready?sectors:0;}
int block_writable(void){return ready&&writable;}
static int transfer(uint32_t type,uint64_t sector,unsigned count,uint8_t *readbuf,const uint8_t *writebuf){
    if(!ready||(type!=4&&(!count||count>BATCH_SECTORS||sector>=sectors||count>sectors-sector))||(type!=0&&!writable))return 0;
    unsigned bytes=count*512;
    if(type==1)for(unsigned i=0;i<bytes;i++)bounce[i]=writebuf[i];
    struct desc *d=(struct desc *)ring;
    req=(struct request){type,0,sector};status=0xff;
    d[0]=(struct desc){kernel_phys(&req),sizeof req,1,1};
    if(type==4)d[1]=(struct desc){kernel_phys(&status),1,2,0};
    else{
        d[1]=(struct desc){kernel_phys(bounce),bytes,(uint16_t)(1|(type==0?2:0)),2};
        d[2]=(struct desc){kernel_phys(&status),1,2,0};
    }
    avail[2+(avail_index%qsize)]=0;
    barrier();avail[1]=++avail_index;barrier();out16(16,0);
    unsigned timeout=20000000;
    while(used[1]==used_index&&--timeout)__asm__ volatile("pause");
    barrier();
    if(!timeout||used[1]!=(uint16_t)(used_index+1))return fail();
    volatile struct used_elem *elems=(volatile struct used_elem *)(used+2);
    unsigned i=used_index++%qsize;
    if(elems[i].id!=0||elems[i].len!=(type==0?bytes+1u:1u))return fail();
    (void)in8(19);
    if(status!=0)return 0;
    if(type==0)for(unsigned j=0;j<bytes;j++)readbuf[j]=bounce[j];
    return 1;
}
int block_read_many(uint64_t sector,unsigned count,uint8_t *data){return data&&transfer(0,sector,count,data,0);}
int block_write_many(uint64_t sector,unsigned count,const uint8_t *data){return data&&transfer(1,sector,count,0,data);}
int block_read(uint64_t sector,uint8_t *data){return block_read_many(sector,1,data);}
int block_write(uint64_t sector,const uint8_t *data){return block_write_many(sector,1,data);}
int block_flush(void){return transfer(4,0,0,0,0);}
