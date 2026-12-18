#include "usb.h"
#include "scsi.h"
#include "pci.h"
#include "iommu.h"
#include "memory.h"
#include <stddef.h>
#include "paging.h"
#include "hal.h"
#include "layout.h"
#include "console.h"
#include "keyboard.h"
#include "mouse.h"
#define RING_N 64u
#define EVENT_N 256u
#define SLOTS 4u
#define SCRATCH_MAX 32u
#define LIMIT 4000000u
#define TYPE(n) ((uint32_t)(n)<<10)
#define IOC 32u
#define CH 16u
struct trb {uint64_t ptr;uint32_t status,ctrl;};
struct ring {
    struct trb trb[RING_N] __attribute__((aligned(4096)));
    unsigned head __attribute__((aligned(4096)));
    unsigned cycle;
};
struct __attribute__((aligned(4096))) erst {uint64_t base;uint32_t size,reserved;};
struct device {
    uint32_t output[32*16] __attribute__((aligned(4096)));
    uint32_t input[33*16] __attribute__((aligned(4096)));
    struct ring ep0,in,out;
    uint8_t data[512] __attribute__((aligned(4096)));
    uint8_t report[64] __attribute__((aligned(64)));
    struct usb_hid hid __attribute__((aligned(4096)));
    struct usb_bulk_disk disk;
    unsigned slot,port,speed,live,pending;
    uint64_t transfer;
};
_Static_assert(offsetof(struct ring,head)==4096,"ring metadata isolation");
_Static_assert(offsetof(struct device,report)-offsetof(struct device,data)<4096,"report DMA page");
_Static_assert(offsetof(struct device,hid)-offsetof(struct device,data)==4096,"USB metadata isolation");
_Static_assert(sizeof(struct erst)==4096,"ERST isolation");
static struct device devices[SLOTS];
static struct device *storage;
static int fail(void);
static void queue_report(struct device *d);
static int dispatch(struct trb e);
static struct ring commands;
static struct trb events[EVENT_N] __attribute__((aligned(4096)));
static struct erst erst __attribute__((aligned(64)));
static uint64_t dcbaa[512] __attribute__((aligned(4096)));
static uint64_t scratch_ptr[512] __attribute__((aligned(4096)));
static uint8_t scratch[SCRATCH_MAX][4096] __attribute__((aligned(4096)));
static unsigned scratch_count,claimed,attempted,isolated;
#ifdef GHOST_HW_LAB
static unsigned dynamic_bulk,bulk_reads,bulk_writes;
#endif
static uintptr_t mmio;
static unsigned span,op,rt,db,ports,slots,stride,ev_head,ev_cycle,ready;
static unsigned keyboard_count,mouse_count,enumerated,ignored,errors;
static uint64_t key_reports,mouse_reports;
static struct pci_device controller;
static uint16_t old_command;
static unsigned stage;
static uint32_t rd(unsigned off){return *(volatile uint32_t *)(mmio+off);}
static void wr(unsigned off,uint32_t v){*(volatile uint32_t *)(mmio+off)=v;}
static void wr64(unsigned off,uint64_t v){wr(off,(uint32_t)v);wr(off+4,(uint32_t)(v>>32));}
static int range(unsigned off,unsigned len){return off<=span&&len<=span-off;}
static int wait_bits(unsigned off,uint32_t mask,uint32_t want){
    for(unsigned i=0;i<LIMIT;i++){if((rd(off)&mask)==want)return 1;__asm__ volatile("pause");}
    return 0;
}
static void zero(void *p,unsigned n){for(unsigned i=0;i<n;i++)((uint8_t *)p)[i]=0;}
static void ring_init(struct ring *r){
    zero(r,sizeof *r);r->cycle=1;
    r->trb[RING_N-1]=(struct trb){kernel_phys(r->trb),0,TYPE(6)|2};
}
static uintptr_t push(struct ring *r,uint64_t p,uint32_t st,uint32_t ctrl){
    volatile struct trb *t=&r->trb[r->head];
    t->ptr=p;t->status=st;hal_barrier();t->ctrl=ctrl|r->cycle;
    uintptr_t at=kernel_phys(t);
    if(++r->head==RING_N-1){
        hal_barrier();r->trb[RING_N-1].ctrl=TYPE(6)|2|r->cycle|(ctrl&CH);
        r->head=0;r->cycle^=1;
    }
    hal_barrier();return at;
}
static int event(struct trb *out){
    volatile struct trb *e=&events[ev_head];
    if((e->ctrl&1)!=ev_cycle)return 0;
    hal_barrier();*out=*e;
    if(++ev_head==EVENT_N){ev_head=0;ev_cycle^=1;}
    wr64(rt+0x38,kernel_phys(&events[ev_head])|8); /* acknowledge EHB */
    return 1;
}
static void port_ack(unsigned p){
    if(!p||p>ports)return;
    unsigned off=op+0x400+16*(p-1);uint32_t v=rd(off);
    wr(off,(v&0x200)|(v&0x00fe0000));
}
static int await(unsigned type,uintptr_t ptr,unsigned slot,unsigned ep,struct trb *out){
    for(unsigned i=0;i<LIMIT;i++){
        struct trb e;
        if(isolated&&iommu_fault_pending(controller))return 0;
        if(!event(&e)){__asm__ volatile("pause");continue;}
        unsigned kind=(e.ctrl>>10)&63;
        if(kind==34){if(!dispatch(e))return 0;continue;}
        if(kind==32&&(e.ctrl>>24)!=slot){if(!dispatch(e))return 0;continue;}
        if(kind!=type||e.ptr!=ptr||(slot&&(e.ctrl>>24)!=slot)||(ep&&((e.ctrl>>16)&31)!=ep)){
            errors++;return 0;
        }
        if(isolated&&iommu_fault_pending(controller))return 0;
        *out=e;return 1;
    }
    errors++;return 0;
}
static int cmd(unsigned type,unsigned slot,uint64_t ptr,unsigned *id){
    uintptr_t addr=push(&commands,ptr,0,TYPE(type)|(slot<<24));wr(db,0);
    struct trb e;
    if(!await(33,addr,slot,0,&e)||(e.status>>24)!=1)return 0;
    if(id)*id=e.ctrl>>24;
    return 1;
}
static uint32_t *ctx(uint32_t *base,unsigned n){return base+n*stride;}
static void slot_ctx(struct device *d,unsigned entries){
    uint32_t *c=ctx(d->input,1);
    c[0]=(d->speed<<20)|(entries<<27);c[1]=d->port<<16;c[2]=0;
}
static void ep_ctx(struct device *d,unsigned ep,unsigned type,unsigned packet,unsigned interval,struct ring *ring){
    uint32_t *c=ctx(d->input,ep+1);
    c[0]=interval<<16;c[1]=(3u<<1)|(type<<3)|(packet<<16);
    uint64_t addr=kernel_phys(ring->trb)|1;
    c[2]=(uint32_t)addr;c[3]=(uint32_t)(addr>>32);
    c[4]=type==4?8:packet|(packet<<16);
}
static int control(struct device *d,unsigned bm,unsigned req,unsigned val,unsigned idx,unsigned n){
    if(n>sizeof d->data)return 0;
    zero(d->data,sizeof d->data);
    unsigned in=bm&128;
    uint64_t setup=bm|((uint64_t)req<<8)|((uint64_t)val<<16)|((uint64_t)idx<<32)|((uint64_t)n<<48);
    push(&d->ep0,setup,8,TYPE(2)|64|(n?(in?3u:2u)<<16:0));
    uintptr_t data=0;
    if(n)data=push(&d->ep0,kernel_phys(d->data),n,TYPE(3)|IOC|(in?1u<<16:0));
    uintptr_t end=push(&d->ep0,0,0,TYPE(4)|IOC|(!n||!in?1u<<16:0));
    wr(db+4*d->slot,1);
    struct trb e;
    if(n&&(!await(32,data,d->slot,1,&e)||(e.status>>24)!=1||(e.status&0xffffff)))return 0;
    return await(32,end,d->slot,1,&e)&&(e.status>>24)==1&&!(e.status&0xffffff);
}
static int enumerate(struct device *d,unsigned port,unsigned speed){
    d->port=port;d->speed=speed;stage=20;
    if(!cmd(9,0,0,&d->slot)||!d->slot||d->slot>slots)return -1;
    ring_init(&d->ep0);ring_init(&d->in);ring_init(&d->out);
    dcbaa[d->slot]=kernel_phys(d->output);
    d->input[1]=3;slot_ctx(d,1);ep_ctx(d,1,4,speed==3?64:8,0,&d->ep0);
    stage=21;
    if(!cmd(11,d->slot,kernel_phys(d->input),0))return -1;
    stage=22;
    if(!control(d,0x80,6,0x100,0,8)||d->data[0]!=18||d->data[1]!=1)return -1;
    unsigned mps=d->data[7];
    if((speed==2&&mps!=8)||(speed==3&&mps!=64)||(mps!=8&&mps!=16&&mps!=32&&mps!=64))return -1;
    if(speed==1&&mps!=8){
        zero(d->input,sizeof d->input);d->input[1]=2;
        ep_ctx(d,1,4,mps,0,&d->ep0);
        /* Evaluate only max packet size; controller preserves dequeue pointer. */
        if(!cmd(13,d->slot,kernel_phys(d->input),0))return -1;
    }
    stage=23;
    if(!control(d,0x80,6,0x100,0,18)||d->data[0]!=18||d->data[1]!=1||!d->data[17])return -1;
    enumerated++;
    stage=24;
    if(!control(d,0x80,6,0x200,0,9)||d->data[0]!=9||d->data[1]!=2)return -1;
    unsigned n=d->data[2]|((unsigned)d->data[3]<<8);
    if(n<9||n>sizeof d->data)return 0;
    if(!control(d,0x80,6,0x200,0,n))return -1;
    if(usb_bulk_parse(d->data,n,&d->disk)){
        if(storage||speed==2)return 0;
        if(speed==3&&(d->disk.in_packet!=512||d->disk.out_packet!=512))return 0;
        if(speed==1&&(d->disk.in_packet>64||d->disk.out_packet>64))return 0;
        unsigned in=d->disk.in,out=d->disk.out;
        zero(d->input,sizeof d->input);d->input[1]=1|(1u<<in)|(1u<<out);
        slot_ctx(d,in>out?in:out);
        ep_ctx(d,in,6,d->disk.in_packet,0,&d->in);
        ep_ctx(d,out,2,d->disk.out_packet,0,&d->out);
        stage=28;if(!cmd(12,d->slot,kernel_phys(d->input),0))return -1;
        stage=29;if(!control(d,0,9,d->disk.configuration,0,0))return -1;
        d->live=1;storage=d;return 1;
    }
    if(!usb_parse(d->data,n,&d->hid))return 0;
    if((d->hid.protocol==1&&keyboard_count)||(d->hid.protocol==2&&mouse_count))return 0;
    unsigned interval=d->hid.interval;
    if(speed==3){if(interval>16)return 0;interval--;}
    else{unsigned f=interval*8;interval=0;while(f>1){f>>=1;interval++;}}
    stage=25;
    zero(d->input,sizeof d->input);d->input[1]=1|(1u<<d->hid.endpoint);
    slot_ctx(d,d->hid.endpoint);
    ep_ctx(d,d->hid.endpoint,7,d->hid.packet,interval,&d->in);
    if(!cmd(12,d->slot,kernel_phys(d->input),0))return -1;
    stage=26;
    if(!control(d,0,9,d->hid.configuration,0,0))return -1;
    stage=27;
    if(!control(d,0x21,11,0,d->hid.interface,0))return -1;
    d->live=1;
    if(d->hid.protocol==1)keyboard_count++;else mouse_count++;
    return 1;
}
static void queue_report(struct device *d){
    d->transfer=push(&d->in,kernel_phys(d->report),d->hid.packet,TYPE(1)|IOC|4);
    d->pending=1;wr(db+4*d->slot,d->hid.endpoint);
}
static int fail(void){
    ready=0;scsi_detach();keyboard_usb_active(0);keyboard_usb_mouse_active(0);mouse_move(0,0,0);
    if(claimed&&mmio&&op&&range(op,8)){
        wr(op,rd(op)&~1u);
        (void)wait_bits(op+4,1,1);
    }
    pci_command(controller,claimed?old_command&~4u:old_command);
    if(isolated)iommu_device_stopped(controller);
    return -1;
}
static int probe(struct pci_device d){
    controller=d;old_command=(uint16_t)pci_read(d,4);stage=1;
    /* QEMU model only. Discover BAR size with decoding and DMA disabled. */
    if((pci_read(d,8)>>8)!=0x0c0330)return -1;
    uint32_t low=pci_read(d,0x10),high=pci_read(d,0x14);
    if((low&7)!=4)return -1;
    pci_command(d,old_command&~7u);
    pci_write(d,0x10,0xffffffff);pci_write(d,0x14,0xffffffff);
    uint64_t mask=((uint64_t)pci_read(d,0x14)<<32)|(pci_read(d,0x10)&~15u);
    pci_write(d,0x10,low);pci_write(d,0x14,high);
    uint64_t bytes=~mask+1,base=((uint64_t)high<<32)|(low&~15u);
    if(bytes<4096||bytes>0x200000||(bytes&(bytes-1))||(base&(bytes-1)))return fail();
    span=(unsigned)bytes;mmio=paging_usb_mmio(base,bytes);
    if(!mmio)return fail();
    pci_command(d,(old_command|2u|0x400u)&~5u);
    stage=2;
    uint32_t cap=rd(0),hcs=rd(4),hcs2=rd(8),hcc=rd(0x10);
    op=cap&255;rt=rd(0x18)&~31u;db=rd(0x14)&~3u;
    ports=hcs>>24;slots=hcs&255;if(slots>SLOTS)slots=SLOTS;
    stride=(hcc&4)?16:8;
    scratch_count=(((hcs2>>21)&31u)<<5)|((hcs2>>27)&31u);
    if(op<0x20||!ports||ports>32||!slots||scratch_count>SCRATCH_MAX||
       !range(op,0x400+16*ports)||!range(rt,0x40)||!range(db,4*(slots+1)))return fail();
    /* No firmware-owned legacy controller takeover. */
    unsigned ext=((hcc>>16)&0xffff)*4;
    for(unsigned i=0;ext&&i<64;i++){
        if(!range(ext,4))return fail();
        uint32_t v=rd(ext);
        if((v&255)==1&&(v&(1u<<16)))return fail();
        unsigned next=(v>>8)&255;if(!next)break;ext+=next*4;
        if(i==63)return fail();
    }
    stage=3;claimed=1;
    if(!wait_bits(op+4,1u<<11,0))return fail();
    wr(op,rd(op)&~1u);if(!wait_bits(op+4,1,1))return fail();
    wr(op,2);if(!wait_bits(op,2,0)||!wait_bits(op+4,1u<<11,0)||!(rd(op+8)&1))return fail();
    stage=4;
    ring_init(&commands);ev_head=0;ev_cycle=1;
    if(scratch_count){
        for(unsigned i=0;i<scratch_count;i++){zero(scratch[i],4096);scratch_ptr[i]=kernel_phys(scratch[i]);}
        dcbaa[0]=kernel_phys(scratch_ptr);
    }
    if(isolated){
        struct dma_page pages[64];unsigned n=0;
        pages[n++]=(struct dma_page){commands.trb,1};
        pages[n++]=(struct dma_page){events,2};
        pages[n++]=(struct dma_page){&erst,1};
        pages[n++]=(struct dma_page){dcbaa,1};
        if(scratch_count){
            pages[n++]=(struct dma_page){scratch_ptr,1};
            for(unsigned i=0;i<scratch_count;i++)pages[n++]=(struct dma_page){scratch[i],3};
        }
        for(unsigned i=0;i<slots;i++){
            struct device *u=&devices[i];
            pages[n++]=(struct dma_page){u->output,3};
            pages[n++]=(struct dma_page){u->input,1};
            pages[n++]=(struct dma_page){u->ep0.trb,1};
            pages[n++]=(struct dma_page){u->in.trb,1};
            pages[n++]=(struct dma_page){u->out.trb,1};
            pages[n++]=(struct dma_page){u->data,3};
        }
        if(n>64||!iommu_usb_domain(d,pages,n))return fail();
    }
    hal_barrier();pci_command(d,(old_command|6u|0x400u)&~1u);
    erst=(struct erst){kernel_phys(events),EVENT_N,0};
    wr(op+0x38,slots);wr64(op+0x30,kernel_phys(dcbaa));
    wr64(op+0x18,kernel_phys(commands.trb)|1);
    wr(rt+0x20,1);wr(rt+0x24,0);wr(rt+0x28,1);
    wr64(rt+0x30,kernel_phys(&erst));wr64(rt+0x38,kernel_phys(events));
    wr(op,1);if(!wait_bits(op+4,1,0))return fail();
    unsigned used=0;
    for(unsigned p=1;p<=ports&&used<SLOTS;p++){
        unsigned off=op+0x400+16*(p-1);
        uint32_t v=rd(off);if(!(v&1))continue;
        unsigned speed=(v>>10)&15;
        if(!speed||speed>3){ignored++;continue;}
        stage=10;wr(off,0x210);
        if(!wait_bits(off,0x12,2)){ignored++;continue;}
        port_ack(p);speed=(rd(off)>>10)&15;
        if(!speed||speed>3){ignored++;continue;}
        struct device *u=&devices[used++];
        int r=enumerate(u,p,speed);
        if(r<0)return fail();
        if(!r){
            ignored++;
            if(!cmd(10,u->slot,0,0))return fail();
            dcbaa[u->slot]=0;u->slot=0;
        }
    }
    stage=30;ready=1;
    keyboard_usb_active(keyboard_count!=0);keyboard_usb_mouse_active(mouse_count!=0);
    for(unsigned i=0;i<SLOTS;i++)if(devices[i].live&&devices[i].hid.protocol)queue_report(&devices[i]);
    return 1;
}
static int storage_io(int in,uint8_t *data,unsigned len){
    if(!ready||!storage||!storage->live||!len||len>512)return -1;
    struct device *d=storage;
    uint8_t *buffer=d->data;
    uintptr_t dma=kernel_phys(d->data);
#ifdef GHOST_HW_LAB
    struct dma_buffer b={0};
    if(dynamic_bulk){
        if(!iommu_buffer_alloc(controller,in?2:1,&b)){fail();return -1;}
        buffer=(uint8_t *)b.cpu;dma=b.iova;
    }
#endif
    if(!in)for(unsigned i=0;i<len;i++)buffer[i]=data[i];
    unsigned ep=in?d->disk.in:d->disk.out;
    uintptr_t ptr=push(in?&d->in:&d->out,dma,len,TYPE(1)|IOC|(in?4:0));
    wr(db+4*d->slot,ep);
    struct trb e;
    if(!await(32,ptr,d->slot,ep,&e)||!d->live){fail();return -1;}
    unsigned cc=e.status>>24,left=e.status&0xffffff;
    if((cc!=1&&!(in&&cc==13))||left>len||(!in&&left)){errors++;fail();return -1;}
    unsigned n=len-left;
    if(in)for(unsigned i=0;i<n;i++)data[i]=buffer[i];
#ifdef GHOST_HW_LAB
    if(dynamic_bulk){
        if(!iommu_buffer_free(controller,&b)){fail();return -1;}
        if(in)bulk_reads++;else bulk_writes++;
    }
#endif
    return (int)n;
}
static const struct pci_driver driver={0x1b36,0x000d,probe};
static int bind_usb(const struct pci_driver *d){
    if(attempted||!iommu_can_bind(isolated))return -1;
    attempted=1;int r=isolated?pci_bind_isolated(d):pci_bind(d);if(r==1&&storage)(void)scsi_attach(storage_io);return r;
}
int usb_init(void){return bind_usb(&driver);}
int usb_lab_isolated(void){
#ifdef GHOST_HW_LAB
    if(attempted||!pci_is_kvm())return -1;
    isolated=1;return bind_usb(&driver);
#else
    return -1;
#endif
}
int usb_lab_init(unsigned device){
#ifdef GHOST_HW_LAB
    static const struct pci_driver amd[]={ {0x1022,0x1503,probe},{0x1022,0x1504,probe},{0x1022,0x1505,probe} };
    if(pci_is_kvm())return device==0?bind_usb(&driver):-1;
    if(device<1503||device>1505)return -1;
    return bind_usb(&amd[device-1503]);
#else
    (void)device;return -1;
#endif
}
static int dispatch(struct trb e){
    unsigned kind=(e.ctrl>>10)&63;
    if(kind==34){
        unsigned port=(unsigned)(e.ptr>>24)&255;port_ack(port);
        if(!port||port>ports)return 0;
        for(unsigned j=0;j<SLOTS;j++)if(devices[j].live&&devices[j].port==port&&!(rd(op+0x400+16*(port-1))&1)){
            devices[j].live=0;
            if(&devices[j]==storage){scsi_detach();storage=0;}
            else if(devices[j].hid.protocol==1){keyboard_count--;keyboard_usb_active(0);}
            else{mouse_count--;keyboard_usb_mouse_active(0);mouse_move(0,0,0);}
        }
        return 1;
    }
    if(kind!=32)return 0;
    struct device *d=0;
    for(unsigned j=0;j<SLOTS;j++)if(devices[j].slot==(e.ctrl>>24)&&devices[j].live)d=&devices[j];
    if(!d)return 1;
    unsigned cc=e.status>>24,left=e.status&0xffffff;
    if(!d->hid.protocol||!d->pending||e.ptr!=d->transfer||((e.ctrl>>16)&31)!=d->hid.endpoint||
       left>d->hid.packet||(cc!=1&&cc!=13))return 0;
    d->pending=0;unsigned n=d->hid.packet-left;
    if(d->hid.protocol==1){if(n==8){keyboard_usb_report(d->report,n);key_reports++;}}
    else if(n>=3){mouse_move((int8_t)d->report[1],(int8_t)d->report[2],d->report[0]&7);mouse_reports++;}
    queue_report(d);return 1;
}
#ifdef GHOST_HW_LAB
static unsigned restart_attempted,restarts;
/* Polling occurs between synchronous transfers. Resume only a clean stop
 * with the original rings intact. Never reset or rebuild a faulted domain. */
static int resume_halt(void){
    if(restart_attempted||dynamic_bulk||!claimed||!pci_is_kvm()||
       rd(op)!=0||(pci_read(controller,4)&6)!=6||!iommu_recovery_allowed(controller))return 0;
    restart_attempted=1;
    hal_barrier();
    wr(op,1);
    if(!wait_bits(op+4,1,0)||!cmd(23,0,0,0)||
       (rd(op+4)&(1u|4u|(1u<<11)|(1u<<12)))||!iommu_recovery_allowed(controller))return 0;
    restarts++;
    return 1;
}
int usb_halt_test(void){
    if(!ready||!isolated||restart_attempted||dynamic_bulk||rd(op)!=1||
       !iommu_recovery_allowed(controller))return -1;
    wr(op,0);
    if(!wait_bits(op+4,1,1))return fail();
    usb_poll();
    return ready&&restarts==1?0:-1;
}
#endif
void usb_poll(void){
    if(!ready)return;
    if((isolated&&iommu_fault_pending(controller))||(rd(op+4)&((1u<<2)|(1u<<12)))){errors++;fail();return;}
#ifdef GHOST_HW_LAB
    if(isolated&&(rd(op+4)&1)){
        if((rd(op+4)&((1u<<11)|(1u<<12)|4u))||!resume_halt()){errors++;fail();return;}
    }
#endif
    for(unsigned i=0;i<32;i++){
        struct trb e;if(!event(&e))break;
        if(!dispatch(e)){errors++;fail();return;}
    }
}
void usb_status(void){
    serial(ready?"xHCI: active (polling)\r\n":"xHCI: unavailable\r\n");
    serial("USB enumerated: ");console_number(enumerated);
    serial("\r\nUSB ignored: ");console_number(ignored);
    serial("\r\nUSB keyboards: ");console_number(ready?keyboard_count:0);
    serial("\r\nUSB mice: ");console_number(ready?mouse_count:0);
    serial("\r\nUSB keyboard reports: ");console_number(key_reports);
    serial("\r\nUSB mouse reports: ");console_number(mouse_reports);
#ifdef GHOST_HW_LAB
    serial("\r\nUSB clean halt restarts: ");console_number(restarts);
#endif
    serial("\r\nUSB errors: ");console_number(errors);
    serial("\r\nUSB stage: ");console_number(stage);serial("\r\nUSB scratchpad pages: ");console_number(scratch_count);serial("\r\n");
}

int usb_dma_fault_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||iommu_fault_pending(controller))return -1;
    /* Halt before removing the event page. No outstanding DMA may
     * legitimately write it until the controller is restarted. */
    wr(op,rd(op)&~1u);
    if(!wait_bits(op+4,1,1)){fail();return -1;}
    uint64_t before[512];
    const volatile uint64_t *words=(const volatile uint64_t *)events;
    for(unsigned i=0;i<512;i++)before[i]=words[i];
    if(!iommu_suspend_page(controller,events)){fail();return -1;}
    wr(op,rd(op)|1);
    if(!wait_bits(op+4,1,0)){fail();return -1;}
    /* No-op command produces a completion event on the denied page. */
    int ok=cmd(23,0,0,0);
    fail();
    if(ok)return -1;
    int fault=iommu_write_fault(controller,kernel_phys(events));
    for(unsigned i=0;i<512;i++)if(before[i]!=words[i])return -1;
    if(!fault||ready||(pci_read(controller,4)&4))return -1;
    serial("USB DMA denied; event page intact; controller quarantined\r\n");
    return fault==2?-95:0;
#else
    return -1;
#endif
}

int usb_dma_alloc_test(void){
#ifdef GHOST_HW_LAB
    if(!ready||!isolated||!scsi_capacity()||iommu_fault_pending(controller))return -1;
    unsigned before=physical_available();
    uint8_t baseline[512],sample[512];
    if(!scsi_read(0,baseline))return -1;
    bulk_reads=bulk_writes=0;dynamic_bulk=1;
    int ok=scsi_read(0,sample);
    dynamic_bulk=0;
    if(!ok||bulk_reads!=2||bulk_writes!=1||physical_available()!=before||!memory_audit())return -1;
    for(unsigned i=0;i<512;i++)if(baseline[i]!=sample[i])return -1;
    serial("USB dynamic DMA: command, data and status transferred with direction-specific permissions PASS\r\n");
    return 0;
#else
    return -1;
#endif
}
