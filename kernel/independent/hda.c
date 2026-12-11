#include "audio.h"
#include "pci.h"
#include "paging.h"
#include "hal.h"
#include "layout.h"
#include "timer.h"
#include "console.h"
#define LIMIT 2000000u
#define DMA_BYTES 131072u
struct bdl_entry {uint64_t addr;uint32_t len,flags;};
static struct bdl_entry bdl[2] __attribute__((aligned(128)));
static uint8_t dma[DMA_BYTES] __attribute__((aligned(4096)));
static uintptr_t mmio;
static unsigned span,sd,codec,dac,pin,ready,stage;
static unsigned errors,last_position;
static struct pci_device controller;
static uint16_t old_command;
static uint8_t r8(unsigned o){return *(volatile uint8_t *)(mmio+o);}
static uint16_t r16(unsigned o){return *(volatile uint16_t *)(mmio+o);}
static uint32_t r32(unsigned o){return *(volatile uint32_t *)(mmio+o);}
static void w8(unsigned o,uint8_t v){*(volatile uint8_t *)(mmio+o)=v;}
static void w16(unsigned o,uint16_t v){*(volatile uint16_t *)(mmio+o)=v;}
static void w32(unsigned o,uint32_t v){*(volatile uint32_t *)(mmio+o)=v;}
static int wait8(unsigned o,unsigned mask,unsigned value){
    for(unsigned i=0;i<LIMIT;i++){if((r8(o)&mask)==value)return 1;__asm__ volatile("pause");}return 0;
}
static int verb(unsigned node,unsigned command,unsigned payload,uint32_t *reply){
    if(!wait8(0x68,1,0))return 0;
    w16(0x68,2);w32(0x60,(codec<<28)|(node<<20)|(command<<8)|payload);
    w16(0x68,1);
    if(!wait8(0x68,3,2))return 0;
    *reply=r32(0x64);w16(0x68,2);return 1;
}
static int set(unsigned n,unsigned command,unsigned payload){uint32_t v;return verb(n,command,payload,&v);}
static int param(unsigned n,unsigned p,uint32_t *v){return verb(n,0xf00,p,v);}
static int fail(void){
    errors++;ready=0;
    if(mmio&&sd&&sd+32<=span){w8(sd,0);(void)wait8(sd,2,0);}
    pci_command(controller,old_command&~4u);return -1;
}
static int probe(struct pci_device d){
    controller=d;old_command=(uint16_t)pci_read(d,4);stage=1;
    if((pci_read(d,8)>>8)!=0x040300)return -1;
    uint32_t bar=pci_read(d,0x10);
    if(bar&1||(bar&6)==2||(bar&6)==6)return -1;
    unsigned wide=(bar&6)==4;
    uint32_t hi=wide?pci_read(d,0x14):0;
    pci_command(d,old_command&~7u);
    pci_write(d,0x10,0xffffffffu);if(wide)pci_write(d,0x14,0xffffffffu);
    uint64_t mask=(pci_read(d,0x10)&~15u)|((uint64_t)(wide?pci_read(d,0x14):0xffffffffu)<<32);
    pci_write(d,0x10,bar);if(wide)pci_write(d,0x14,hi);
    uint64_t bytes=~mask+1,base=((uint64_t)hi<<32)|(bar&~15u);
    if(bytes<4096||bytes>0x200000||(bytes&(bytes-1))||(base&(bytes-1)))return fail();
    span=(unsigned)bytes;mmio=paging_hda_mmio(base,bytes);if(!mmio)return fail();
    pci_command(d,(old_command|6u|0x400u)&~1u);
    stage=2;
    w32(0x20,0);w8(0x4c,0);w8(0x5c,0);
    w32(8,0);if(!wait8(8,1,0))return fail();
    w32(8,1);if(!wait8(8,1,1))return fail();
    unsigned mask_codec=0;
    for(unsigned i=0;i<LIMIT;i++){mask_codec=r16(0xe)&0x7fff;if(mask_codec)break;}
    if(!mask_codec)return fail();
    while(!(mask_codec&(1u<<codec)))codec++;
    unsigned gcap=r16(0),iss=(gcap>>8)&15,oss=(gcap>>12)&15;
    sd=0x80+32*iss;if(!oss||sd+32>span)return fail();
    stage=3;
    uint32_t v;
    if(!param(0,4,&v))return fail();
    unsigned first=(v>>16)&255,count=v&255,afg=0;
    if(!count||count>32||first+count>128)return fail();
    for(unsigned n=first;n<first+count;n++)if(param(n,5,&v)&&(v&255)==1){afg=n;break;}
    if(!afg||!param(afg,4,&v))return fail();
    first=(v>>16)&255;count=v&255;
    if(!count||count>32||first+count>128)return fail();
    for(unsigned n=first;n<first+count;n++){
        if(!param(n,9,&v))return fail();
        if(((v>>20)&15)!=4||!(v&(1u<<8)))continue;
        uint32_t caps,links,conn;
        if(!param(n,0xc,&caps)||!(caps&16)||!param(n,0xe,&links)||links!=1||
           !verb(n,0xf02,0,&conn)||!(conn&127)||(conn&128))continue;
        unsigned candidate=conn&127;
        if(candidate<first||candidate>=first+count||!param(candidate,9,&v)||((v>>20)&15)!=0||!(v&1))continue;
        dac=candidate;pin=n;break;
    }
    if(!dac||!pin)return fail();
    stage=4;
    if(!set(afg,0x705,0)||!set(dac,0x705,0)||!set(pin,0x705,0)||
       !set(pin,0x707,0x40)||!set(pin,0x701,0)||!set(dac,0x706,0x10))return fail();
    /* Output amplifier, when implemented: unmute at unity/maximum codec step.
       Software volume remains the user-controlled gain. */
    if(!param(dac,9,&v))return fail();
    if(v&4){
        uint32_t cap;
        if(!param((v&8)?dac:afg,0x12,&cap)||!set(dac,0x300,0xb000|(cap&127)))return fail();
    }
    ready=1;stage=5;return 1;
}
static const struct pci_driver driver={0x8086,0x2668,probe};
int hda_init(void){return pci_bind(&driver);}
int hda_play(const int16_t *samples,unsigned frames,unsigned rate){
    if(!ready)return -19;
    if(!samples||!frames||frames>16384||(rate!=44100&&rate!=48000))return -22;
    unsigned bytes=frames*4;
    /* Round the first segment to a 128-byte DMA boundary; second is silence. */
    unsigned data_len=(bytes+127)&~127u;
    unsigned silence=rate*4/5;silence=(silence+127)&~127u;
    if(data_len+silence>sizeof dma)return -27;
    for(unsigned i=0;i<bytes;i++)dma[i]=((const uint8_t *)samples)[i];
    for(unsigned i=bytes;i<data_len+silence;i++)dma[i]=0;
    bdl[0]=(struct bdl_entry){kernel_phys(dma),data_len,1};
    bdl[1]=(struct bdl_entry){kernel_phys((dma+data_len)),silence,1};
    w8(sd,0);if(!wait8(sd,2,0))goto bad;
    w8(sd,1);if(!wait8(sd,1,1))goto bad;
    w8(sd,0);if(!wait8(sd,1,0))goto bad;
    w8(sd+3,0x1c);w32(sd+8,data_len+silence);w16(sd+12,1);
    unsigned fmt=rate==44100?0x4011:0x11;
    w16(sd+18,(uint16_t)fmt);w32(sd+24,(uint32_t)kernel_phys(bdl));w32(sd+28,0);
    w8(sd+2,0x10);
    if(!set(dac,0x200,fmt)||!set(dac,0x706,0x10))goto bad;
    if(!timer_schedule_enable())goto bad;
    hal_barrier();w8(sd,2);
    uint64_t start=timer_ticks;
    unsigned ticks=(frames*100+rate-1)/rate+8;
    int ok=0;last_position=0;
    while(timer_ticks-start<ticks+100){
        unsigned pos=r32(sd+4);
        if(r8(sd+3)&0x18||pos>=data_len+silence)break;
        if(pos>last_position)last_position=pos;
        if(timer_ticks-start>=ticks&&last_position>=data_len){ok=1;break;}
        hal_irq_window();
    }
    w8(sd,0);int stopped=wait8(sd,2,0);
    int masked=timer_schedule_disable();
    if(ok&&stopped&&masked)return 0;
bad:
    fail();return -5;
}
void hda_status(void){
    serial(ready?"HDA: active (polling)\r\n":"HDA: unavailable\r\n");
    serial("HDA stage: ");console_number(stage);serial("\r\nCodec: ");console_number(codec);
    serial("\r\nDAC: ");console_number(dac);serial("\r\nPin: ");console_number(pin);
    serial("\r\nAudio DMA position: ");console_number(last_position);
    serial("\r\nAudio errors: ");console_number(errors);serial("\r\n");
}
