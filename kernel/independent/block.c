#include "block.h"
#include "pci.h"
#include <stddef.h>
#define MAXQ 256
struct desc {uint64_t addr;uint32_t len;uint16_t flags,next;};
struct used_elem {uint32_t id,len;};
struct request {uint32_t type,reserved;uint64_t sector;};
_Static_assert(sizeof(struct desc)==16,"descriptor layout");
static uint8_t ring[12288] __attribute__((aligned(4096)));
static struct request req;
static uint8_t bounce[512] __attribute__((aligned(16)));
static volatile uint8_t status;
static struct pci_device dev;
static uint16_t io,qsize,avail_index,used_index,old_command;
static volatile uint16_t *avail,*used;
static uint64_t sectors;
static unsigned pci_count,ready,writable;
static void out8(unsigned off,uint8_t v){__asm__ volatile("outb %0,%1"::"a"(v),"Nd"((uint16_t)(io+off)):"memory");}
static void out16(unsigned off,uint16_t v){__asm__ volatile("outw %0,%1"::"a"(v),"Nd"((uint16_t)(io+off)):"memory");}
static void out32(unsigned off,uint32_t v){__asm__ volatile("outl %0,%1"::"a"(v),"Nd"((uint16_t)(io+off)):"memory");}
static uint8_t in8(unsigned off){uint8_t v;__asm__ volatile("inb %1,%0":"=a"(v):"Nd"((uint16_t)(io+off)):"memory");return v;}
static uint16_t in16(unsigned off){uint16_t v;__asm__ volatile("inw %1,%0":"=a"(v):"Nd"((uint16_t)(io+off)):"memory");return v;}
static uint32_t in32(unsigned off){uint32_t v;__asm__ volatile("inl %1,%0":"=a"(v):"Nd"((uint16_t)(io+off)):"memory");return v;}
static void barrier(void){__asm__ volatile("mfence":::"memory");}
static int fail(void){
    ready=0;writable=0;
    out8(18,0x80);
    pci_command(dev,old_command&~4u);
    return 0;
}
int block_init(void){
    int found=pci_find_virtio_block(&dev,&pci_count);
    if(found!=1)return found;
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
    out32(8,(uint32_t)((uintptr_t)ring>>12));
    sectors=((uint64_t)in32(24)<<32)|in32(20);
    out8(18,7);
    if((in8(18)&7)!=7||!sectors){fail();return -1;}
    ready=1;return 1;
}
unsigned block_pci_count(void){return pci_count;}
uint64_t block_capacity(void){return ready?sectors:0;}
int block_writable(void){return ready&&writable;}
static int transfer(uint32_t type,uint64_t sector,uint8_t *readbuf,const uint8_t *writebuf){
    if(!ready||(type!=4&&sector>=sectors)||(type!=0&&!writable))return 0;
    if(type==1)for(unsigned i=0;i<512;i++)bounce[i]=writebuf[i];
    struct desc *d=(struct desc *)ring;
    req=(struct request){type,0,sector};status=0xff;
    d[0]=(struct desc){(uintptr_t)&req,sizeof req,1,1};
    if(type==4)d[1]=(struct desc){(uintptr_t)&status,1,2,0};
    else{
        d[1]=(struct desc){(uintptr_t)bounce,512,(uint16_t)(1|(type==0?2:0)),2};
        d[2]=(struct desc){(uintptr_t)&status,1,2,0};
    }
    avail[2+(avail_index%qsize)]=0;
    barrier();avail[1]=++avail_index;barrier();out16(16,0);
    unsigned timeout=20000000;
    while(used[1]==used_index&&--timeout)__asm__ volatile("pause");
    barrier();
    if(!timeout||used[1]!=(uint16_t)(used_index+1))return fail();
    volatile struct used_elem *elems=(volatile struct used_elem *)(used+2);
    unsigned i=used_index++%qsize;
    if(elems[i].id!=0||elems[i].len!=(type==0?513u:1u))return fail();
    (void)in8(19);
    if(status!=0)return 0;
    if(type==0)for(unsigned j=0;j<512;j++)readbuf[j]=bounce[j];
    return 1;
}
int block_read(uint64_t sector,uint8_t *data){return transfer(0,sector,data,0);}
int block_write(uint64_t sector,const uint8_t *data){return transfer(1,sector,0,data);}
int block_flush(void){return transfer(4,0,0,0);}
