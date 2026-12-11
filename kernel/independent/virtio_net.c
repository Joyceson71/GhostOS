#include "netdev.h"
#include "pci.h"
#include "hal.h"
#include "layout.h"
#define MAXQ 256u
#define RX_COUNT 8u
#define HDR 10u
#define BUF (HDR+NET_FRAME_MAX)
struct desc {uint64_t addr;uint32_t len;uint16_t flags,next;};
struct elem {uint32_t id,len;};
struct queue {
    uint8_t ring[12288] __attribute__((aligned(4096)));
    volatile uint16_t *avail,*used;
    uint16_t size,posted,consumed;
};
static struct queue rx,tx;
static uint8_t rxbuf[RX_COUNT][BUF],txbuf[BUF];
static unsigned outstanding[RX_COUNT],ready;
static struct pci_device dev;
static uint16_t io,old_command;
static uint8_t mac[6];
static int fail(void){
    ready=0;hal_out8(io+18,0x80);pci_command(dev,old_command&~4u);return 0;
}
static int setup(struct queue *q,unsigned idx){
    hal_out16(io+14,(uint16_t)idx);
    q->size=hal_in16(io+12);
    if(q->size<RX_COUNT||q->size>MAXQ||(q->size&(q->size-1))||hal_in32(io+8))return 0;
    for(unsigned i=0;i<sizeof q->ring;i++)q->ring[i]=0;
    q->avail=(volatile uint16_t *)(q->ring+16*q->size);
    q->used=(volatile uint16_t *)(q->ring+((16*q->size+6+2*q->size+4095)&~4095u));
    q->avail[0]=1; /* suppress queue interrupts; poll completions */
    hal_out32(io+8,(uint32_t)(kernel_phys(q->ring)>>12));return 1;
}
static void post(struct queue *q,unsigned id){
    q->avail[2+q->posted%q->size]=(uint16_t)id;
    hal_barrier();q->avail[1]=++q->posted;hal_barrier();
}
static int take(struct queue *q,struct elem *e,unsigned limit){
    uint16_t delta=(uint16_t)(q->used[1]-q->consumed);
    if(!delta)return 0;
    if(delta>limit){fail();return -1;}
    hal_barrier();
    volatile struct elem *v=(volatile struct elem *)(q->used+2);
    *e=v[q->consumed++%q->size];return 1;
}
static int probe(struct pci_device d){
    dev=d;uint32_t bar=pci_read(d,0x10);
    if(!(bar&1)||!(bar&~3u)||(bar&~3u)>0xffc0)return -1;
    io=(uint16_t)(bar&~3u);old_command=(uint16_t)pci_read(d,4);
    pci_command(d,old_command|5u);
    hal_out8(io+18,0);
    if(hal_in8(io+18)){fail();return -1;}
    hal_out8(io+18,1);hal_out8(io+18,3);
    uint32_t features=hal_in32(io);
    if(!(features&(1u<<5))){fail();return -1;}
    /* Only MAC feature; legacy header is ten bytes without merged buffers. */
    hal_out32(io+4,1u<<5);
    for(unsigned i=0;i<6;i++)mac[i]=hal_in8(io+20+i);
    unsigned any=0;
    for(unsigned i=0;i<6;i++){any|=mac[i];if(mac[i]!=hal_in8(io+20+i)){fail();return -1;}}
    if(!any||(mac[0]&1)||!setup(&rx,0)||!setup(&tx,1)){fail();return -1;}
    struct desc *dsc=(struct desc *)rx.ring;
    for(unsigned i=0;i<RX_COUNT;i++){
        dsc[i]=(struct desc){kernel_phys(rxbuf[i]),BUF,2,0};outstanding[i]=1;post(&rx,i);
    }
    hal_out8(io+18,7);
    if((hal_in8(io+18)&7)!=7){fail();return -1;}
    ready=1;hal_out16(io+16,0);return 1;
}
static int send(const uint8_t *p,unsigned n){
    if(!ready||n<14||n>NET_FRAME_MAX)return 0;
    for(unsigned i=0;i<HDR;i++)txbuf[i]=0;
    for(unsigned i=0;i<n;i++)txbuf[HDR+i]=p[i];
    unsigned padded=n<60?60:n;
    for(unsigned i=n;i<padded;i++)txbuf[HDR+i]=0;
    ((struct desc *)tx.ring)[0]=(struct desc){kernel_phys(txbuf),HDR+padded,0,0};
    post(&tx,0);hal_out16(io+16,1);
    struct elem e;
    for(unsigned i=0;i<20000000;i++){
        int r=take(&tx,&e,1);
        if(r<0)return 0;
        if(r){if(e.id)return fail();(void)hal_in8(io+19);return 1;}
        __asm__ volatile("pause");
    }
    return fail();
}
static int receive(uint8_t *p,unsigned cap){
    if(!ready)return -1;
    struct elem e;int r=take(&rx,&e,RX_COUNT);
    if(r<=0)return r;
    if(e.id>=RX_COUNT||!outstanding[e.id]||e.len>BUF){fail();return -1;}
    outstanding[e.id]=0;
    unsigned n=e.len>=HDR?e.len-HDR:0;
    int valid=n>=14&&n<=cap&&!rxbuf[e.id][0]&&!rxbuf[e.id][1];
    if(valid)for(unsigned i=0;i<n;i++)p[i]=rxbuf[e.id][HDR+i];
    outstanding[e.id]=1;post(&rx,e.id);hal_out16(io+16,0);(void)hal_in8(io+19);
    return valid?(int)n:0;
}
static const struct pci_driver driver={0x1af4,0x1000,probe};
int virtio_net_init(struct net_device *out){
    int r=pci_bind(&driver);
    if(r==1){for(unsigned i=0;i<6;i++)out->mac[i]=mac[i];out->send=send;out->receive=receive;}
    return r;
}
