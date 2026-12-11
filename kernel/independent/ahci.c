#include "storage.h"
#include "pci.h"
#include "paging.h"
#include "hal.h"
#include "layout.h"
#define LIMIT 8000000u
struct header {uint16_t flags,prdtl;uint32_t transferred;uint64_t table;uint32_t reserved[4];};
struct table {uint8_t fis[64],atapi[16],reserved[48];uint64_t addr;uint32_t reserved2,bytes;};
static struct header headers[32] __attribute__((aligned(1024)));
static struct table table __attribute__((aligned(128)));
static uint8_t fis[256] __attribute__((aligned(256))),data[512] __attribute__((aligned(512)));
static uintptr_t mmio;
static unsigned port,ready,span;
static uint64_t sectors;
static struct pci_device dev;
static uint16_t old;
static uint32_t rd(unsigned o){return *(volatile uint32_t *)(mmio+o);}
static void wr(unsigned o,uint32_t v){*(volatile uint32_t *)(mmio+o)=v;}
static int wait(unsigned off,uint32_t mask,uint32_t want){
    for(unsigned i=0;i<LIMIT;i++){if((rd(off)&mask)==want)return 1;__asm__ volatile("pause");}return 0;
}
static int stop(void){
    wr(port+0x18,rd(port+0x18)&~1u);
    if(!wait(port+0x18,1u<<15,0))return 0;
    wr(port+0x18,rd(port+0x18)&~16u);
    return wait(port+0x18,1u<<14,0);
}
static int fail(void){
    ready=0;sectors=0;
    if(mmio&&port)(void)stop();
    pci_command(dev,old&~4u);return 0;
}
static int issue(unsigned opcode,uint64_t lba){
    if(!wait(port+0x20,0x88,0)||rd(port+0x38)||rd(port+0x34))return fail();
    table=(struct table){0};headers[0]=(struct header){.flags=5,.prdtl=1,.table=kernel_phys(&table)};
    table.fis[0]=0x27;table.fis[1]=0x80;table.fis[2]=(uint8_t)opcode;
    if(opcode==0x25){
        table.fis[4]=(uint8_t)lba;table.fis[5]=(uint8_t)(lba>>8);table.fis[6]=(uint8_t)(lba>>16);table.fis[7]=0x40;
        table.fis[8]=(uint8_t)(lba>>24);table.fis[9]=(uint8_t)(lba>>32);table.fis[10]=(uint8_t)(lba>>40);table.fis[12]=1;
    }
    table.addr=kernel_phys(data);table.bytes=511;
    wr(port+0x10,~0u);wr(port+0x30,~0u);hal_barrier();wr(port+0x38,1);
    for(unsigned i=0;i<LIMIT;i++){
        if(rd(port+0x10)&0x78000000u)return fail();
        if(!(rd(port+0x38)&1)){
            hal_barrier();
            if((rd(port+0x20)&1)||((volatile struct header *)headers)[0].transferred!=512)return fail();
            return 1;
        }__asm__ volatile("pause");
    }return fail();
}
static uint16_t word(unsigned i){return data[i*2]|((uint16_t)data[i*2+1]<<8);}
static int probe(struct pci_device d){
    dev=d;old=(uint16_t)pci_read(d,4);
    if((pci_read(d,8)>>8)!=0x010601)return -1;
    uint32_t bar=pci_read(d,0x24);if(bar&15)return -1;
    pci_command(d,old&~7u);pci_write(d,0x24,~0u);uint32_t mask=pci_read(d,0x24)&~15u;pci_write(d,0x24,bar);
    uint64_t size=(uint64_t)(~mask)+1;
    if(size<4096||size>0x200000||(size&(size-1))||(bar&(size-1)))goto bad;
    span=(unsigned)size;mmio=paging_storage_mmio(1,bar,size);if(!mmio)goto bad;
    pci_command(d,(old|2u|0x400u)&~5u);
    /* No BIOS ownership handoff or whole-controller reset. */
    if((rd(0x24)&1)&&(rd(0x28)&1))goto bad;
    unsigned np=(rd(0)&31)+1,pi=rd(0xc);
    if(span<0x100+np*0x80)goto bad;
    for(unsigned i=0;i<np;i++)if(pi&(1u<<i)){
        unsigned p=0x100+i*0x80;
        if((rd(p+0x28)&0xf0f)==0x103&&rd(p+0x24)==0x101){
            if(port){port=0;goto bad;}port=p;
        }
    }
    if(!port){pci_command(d,old);return -1;}
    if(rd(port+0x38)||rd(port+0x34))goto bad;
    wr(4,(rd(4)|0x80000000u)&~2u);
    if(!stop())goto bad;
    wr(port+0x14,0);wr(port+0x10,~0u);
    wr(port,(uint32_t)kernel_phys(headers));wr(port+4,0);
    wr(port+8,(uint32_t)kernel_phys(fis));wr(port+12,0);
    pci_command(d,(old|6u|0x400u)&~1u);
    wr(port+0x18,rd(port+0x18)|16u);wr(port+0x18,rd(port+0x18)|1u);
    if(!issue(0xec,0)||!(word(83)&(1u<<10))||(word(0)&0x8000))goto bad;
    if((word(106)&0xd000)==0x5000&&((uint32_t)word(117)|((uint32_t)word(118)<<16))!=256)goto bad;
    sectors=(uint64_t)word(100)|((uint64_t)word(101)<<16)|((uint64_t)word(102)<<32)|((uint64_t)word(103)<<48);
    if(!sectors||sectors>0x1000000000000ULL)goto bad;
    ready=1;return 1;
bad:fail();return -1;
}
static const struct pci_driver driver={0x8086,0x2922,probe};
int ahci_init(void){return pci_bind(&driver);}
uint64_t ahci_capacity(void){return ready?sectors:0;}
int ahci_read(uint64_t lba,uint8_t *out){
    if(!ready||!out||lba>=sectors||!issue(0x25,lba))return 0;
    for(unsigned i=0;i<512;i++)out[i]=data[i];
    return 1;
}
