#include "net.h"
#include "netdev.h"
#include "timer.h"
#include "console.h"
#include "hal.h"
#define LOCAL 0x0a00020fu
#define PEER 0x0a000202u
#define UDP_LOCAL 40000u
#define UDP_PEER 9000u
#define UDP_ECHO 9001u
#define MAX_MSG 96u
static struct net_device dev;
static unsigned ready,arp_known,waiting,matched;
static uint8_t peer_mac[6],rx[NET_FRAME_MAX],tx[NET_FRAME_MAX],expected[MAX_MSG];
static unsigned expected_len;
static uint16_t seq,ip_id;
static uint64_t arp_tick,rx_count,tx_count,drops;
static uint16_t get16(const uint8_t *p){return (uint16_t)((p[0]<<8)|p[1]);}
static uint32_t get32(const uint8_t *p){return ((uint32_t)get16(p)<<16)|get16(p+2);}
static void put16(uint8_t *p,uint16_t n){p[0]=(uint8_t)(n>>8);p[1]=(uint8_t)n;}
static void put32(uint8_t *p,uint32_t n){put16(p,(uint16_t)(n>>16));put16(p+2,(uint16_t)n);}
static void copy(uint8_t *d,const uint8_t *s,unsigned n){for(unsigned i=0;i<n;i++)d[i]=s[i];}
static int equal(const uint8_t *a,const uint8_t *b,unsigned n){for(unsigned i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int unicast(const uint8_t *p){unsigned any=0;for(unsigned i=0;i<6;i++)any|=p[i];return any&&!(p[0]&1);}
static uint32_t sum(const uint8_t *p,unsigned n,uint32_t s){
    while(n>=2){s+=get16(p);p+=2;n-=2;}
    if(n)s+=(uint32_t)p[0]<<8;
    return s;
}
static uint16_t finish(uint32_t s){while(s>>16)s=(s&0xffff)+(s>>16);return (uint16_t)~s;}
static uint16_t checksum(const uint8_t *p,unsigned n){return finish(sum(p,n,0));}
static uint16_t udp_sum(uint32_t src,uint32_t dst,const uint8_t *p,unsigned n){
    return finish(sum(p,n,(src>>16)+(src&0xffff)+(dst>>16)+(dst&0xffff)+17+n));
}
static int send(unsigned n){
    if(!dev.send(tx,n)){ready=0;return 0;}tx_count++;return 1;
}
static void eth(const uint8_t *dst,uint16_t type){
    copy(tx,dst,6);copy(tx+6,dev.mac,6);put16(tx+12,type);
}
static int arp(unsigned op,const uint8_t *dst){
    eth(dst,0x806);uint8_t *a=tx+14;
    put16(a,1);put16(a+2,0x800);a[4]=6;a[5]=4;put16(a+6,(uint16_t)op);
    copy(a+8,dev.mac,6);put32(a+14,LOCAL);
    for(unsigned i=0;i<6;i++)a[18+i]=op==1?0:dst[i];
    put32(a+24,PEER);return send(42);
}
static uint8_t *ipv4(const uint8_t *dst,unsigned proto,unsigned n){
    eth(dst,0x800);uint8_t *p=tx+14;
    for(unsigned i=0;i<20;i++)p[i]=0;
    p[0]=0x45;put16(p+2,(uint16_t)(20+n));put16(p+4,++ip_id);
    put16(p+6,0x4000);p[8]=64;p[9]=(uint8_t)proto;
    put32(p+12,LOCAL);put32(p+16,PEER);put16(p+10,checksum(p,20));
    return p+20;
}
static int icmp(const uint8_t *dst,const uint8_t *data,unsigned n,unsigned type){
    uint8_t *p=ipv4(dst,1,n);copy(p,data,n);
    p[0]=(uint8_t)type;p[2]=p[3]=0;put16(p+2,checksum(p,n));return send(34+n);
}
static int udp(const uint8_t *dst,unsigned src,unsigned dest,const uint8_t *data,unsigned n){
    uint8_t *p=ipv4(dst,17,8+n);
    put16(p,(uint16_t)src);put16(p+2,(uint16_t)dest);put16(p+4,(uint16_t)(8+n));put16(p+6,0);
    copy(p+8,data,n);uint16_t c=udp_sum(LOCAL,PEER,p,n+8);put16(p+6,c?c:0xffff);return send(42+n);
}
static void frame(const uint8_t *f,unsigned n){
    static const uint8_t broadcast[6]={255,255,255,255,255,255};
    if(n<14||!unicast(f+6)){drops++;return;}
    unsigned type=get16(f+12);
    if(type==0x806){
        if(n<42||(!equal(f,dev.mac,6)&&!equal(f,broadcast,6))){drops++;return;}
        const uint8_t *a=f+14;unsigned op=get16(a+6);
        if(get16(a)!=1||get16(a+2)!=0x800||a[4]!=6||a[5]!=4||
           get32(a+14)!=PEER||get32(a+24)!=LOCAL||!equal(a+8,f+6,6)||
           (op!=1&&op!=2)||(op==2&&(!equal(f,dev.mac,6)||!equal(a+18,dev.mac,6)))){drops++;return;}
        if(op==1){(void)arp(2,f+6);}
        else if(waiting==1){copy(peer_mac,f+6,6);arp_known=1;arp_tick=timer_ticks;matched=1;}
        return;
    }
    if(type!=0x800||!equal(f,dev.mac,6)||n<34){drops++;return;}
    const uint8_t *p=f+14;unsigned len=get16(p+2);
    if(p[0]!=0x45||len<20||len>n-14||len>1500||!p[8]||
       (get16(p+6)&0xbfff)||checksum(p,20)||get32(p+12)!=PEER||get32(p+16)!=LOCAL){drops++;return;}
    const uint8_t *l=p+20;unsigned size=len-20;
    if(p[9]==1){
        if(size<8||size>8+MAX_MSG||l[1]||checksum(l,size)){drops++;return;}
        if(l[0]==8)(void)icmp(f+6,l,size,0);
        else if(l[0]==0&&waiting==2&&equal(f+6,peer_mac,6)&&get16(l+4)==0x4748&&
                get16(l+6)==seq&&size==8+expected_len&&equal(l+8,expected,expected_len))matched=1;
        else drops++;
    }else if(p[9]==17){
        if(size<8||size>8+MAX_MSG||get16(l+4)!=size||!get16(l)||
           (get16(l+6)&&udp_sum(PEER,LOCAL,l,size))){drops++;return;}
        if(get16(l+2)==UDP_ECHO)(void)udp(f+6,UDP_ECHO,get16(l),l+8,size-8);
        else if(waiting==3&&equal(f+6,peer_mac,6)&&get16(l)==UDP_PEER&&get16(l+2)==UDP_LOCAL&&
                size==8+expected_len&&equal(l+8,expected,expected_len))matched=1;
        else drops++;
    }else drops++;
}
int net_init(void){int r=virtio_net_init(&dev);ready=r==1;return r;}
void net_poll(void){
    if(!ready)return;
    for(unsigned i=0;i<8;i++){
        int n=dev.receive(rx,sizeof rx);
        if(n<0){ready=0;break;}
        if(!n)break;
        rx_count++;frame(rx,(unsigned)n);
        if(!ready)break;
    }
}
static int wait(unsigned ticks){
    uint64_t start=timer_ticks;
    while(ready&&!matched&&timer_ticks-start<ticks){net_poll();hal_irq_window();}
    return ready&&matched;
}
static int resolve(void){
    if(arp_known&&timer_ticks-arp_tick<6000)return 1;
    static const uint8_t broadcast[6]={255,255,255,255,255,255};
    arp_known=0;waiting=1;matched=0;
    int ok=arp(1,broadcast)&&wait(100);waiting=0;return ok;
}
static int begin(void){
    if(!ready){serial("network unavailable\r\n");return 0;}
    if(!timer_schedule_enable()){serial("network timer unavailable\r\n");return 0;}
    return 1;
}
static void end(void){waiting=0;if(!timer_schedule_disable()){serial("network timer failure\r\n");ready=0;}}
void net_ping(void){
    if(!begin())return;
    if(!resolve()){serial("ARP timeout\r\n");end();return;}
    uint8_t msg[13]={8,0,0,0,0x47,0x48,0,0,'g','h','o','s','t'};
    put16(msg+6,++seq);expected_len=5;copy(expected,msg+8,5);
    matched=0;waiting=2;
    int ok=icmp(peer_mac,msg,sizeof msg,8)&&wait(100);
    serial(ok?"ICMP echo reply from 10.0.2.2\r\n":"ICMP timeout\r\n");end();
}
void net_udp(const char *s){
    unsigned n=0;while(s[n]&&n<=MAX_MSG)n++;
    if(!n||n>MAX_MSG){serial("UDP message must be 1-96 bytes\r\n");return;}
    if(!begin())return;
    if(!resolve()){serial("ARP timeout\r\n");end();return;}
    copy(expected,(const uint8_t *)s,n);expected_len=n;matched=0;waiting=3;
    int ok=udp(peer_mac,UDP_LOCAL,UDP_PEER,expected,n)&&wait(100);
    serial(ok?"UDP echo reply: ":"UDP timeout\r\n");
    if(ok){console_text(expected,n);serial("\r\n");}end();
}
void net_status(void){
    serial(ready?"VirtIO network: active\r\n":"VirtIO network: unavailable\r\n");
    if(ready)serial("IPv4: 10.0.2.15/24 peer 10.0.2.2\r\n");
    serial("RX frames: ");console_number(rx_count);
    serial("\r\nTX frames: ");console_number(tx_count);
    serial("\r\nRejected frames: ");console_number(drops);serial("\r\n");
}
int net_test(void){
    const uint8_t b[]={0x01,0x02,0x03,0x04,0x05};
    if(checksum(b,sizeof b)!=0xf6f9)return 0;
    uint8_t ip[20]={0x45,0,0,20,0,0,0x40,0,64,17,0,0,10,0,2,15,10,0,2,2};
    put16(ip+10,checksum(ip,20));
    if(checksum(ip,20))return 0;
    uint8_t u[11]={0x9c,0x40,0x23,0x28,0,11,0,0,'a','b','c'};
    put16(u+6,udp_sum(LOCAL,PEER,u,sizeof u));
    return udp_sum(LOCAL,PEER,u,sizeof u)==0;
}
