#include "net.h"
#include "netdev.h"
#include "timer.h"
#include "console.h"
#include "hal.h"
#include "process.h"
#include "user.h"
#include "paging.h"
#define DEFAULT_LOCAL 0x0a00020fu
static uint32_t local=DEFAULT_LOCAL;
#define LOCAL local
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
#define SOCKS 4u

#define DNS_PORT 40001u
#define DHCP_XID 0x47484f53u
static const uint8_t broadcast[6]={255,255,255,255,255,255};
struct socket_slot {unsigned owner,handle,port,length,full,armed;uint8_t data[MAX_MSG];};
static struct socket_slot sockets[SOCKS];
static unsigned next_socket=1;
static uint64_t socket_arp_tick;
static unsigned dhcp_state,dns_ok;
static uint32_t dhcp_offer,dns_address,dhcp_xid=DHCP_XID;
static uint16_t dns_id;
enum {TCP_IDLE,TCP_SYN,TCP_EST,TCP_FIN,TCP_DONE,TCP_ERROR};
struct tcp_conn {
    unsigned state,peer_fin,local_fin,port,remote,owner,handle;
    uint32_t snd,una,rcv;
    unsigned size;
    uint8_t response[512];
    uint32_t retry_seq;
    uint64_t deadline;
    unsigned retry_len,retries,window;
    uint8_t retry[96];
};
static struct tcp_conn http_conn,streams[4];
static unsigned tcp_serial;
static unsigned echo_enabled;
static uint64_t filtered_in,filtered_out;
static int tcp_allowed(unsigned port){return port==80||port==8080;}
static struct tcp_conn *tcp_find(unsigned port,unsigned remote){
    if(http_conn.state&&http_conn.state!=TCP_DONE&&http_conn.state!=TCP_ERROR&&http_conn.port==port&&http_conn.remote==remote)return &http_conn;
    for(unsigned i=0;i<4;i++)if(streams[i].owner&&streams[i].state!=TCP_IDLE&&streams[i].state!=TCP_DONE&&streams[i].state!=TCP_ERROR&&streams[i].port==port&&streams[i].remote==remote)return &streams[i];
    return 0;
}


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
static uint16_t transport_sum(uint32_t src,uint32_t dst,unsigned proto,const uint8_t *p,unsigned n){
    return finish(sum(p,n,(src>>16)+(src&0xffff)+(dst>>16)+(dst&0xffff)+proto+n));
}
static uint16_t udp_sum(uint32_t src,uint32_t dst,const uint8_t *p,unsigned n){
    return transport_sum(src,dst,17,p,n);
}
static int outbound(unsigned n){
    if(n<42)return 0;
    unsigned type=get16(tx+12);
    if(type==0x806)return get32(tx+28)==LOCAL&&get32(tx+38)==PEER;
    if(type!=0x800||tx[14]!=0x45)return 0;
    unsigned proto=tx[23],src=get16(tx+34),dst=get16(tx+36);
    if(proto==17&&src==68&&dst==67)return waiting==5&&get32(tx+26)==0&&get32(tx+30)==0xffffffffu;
    if(get32(tx+26)!=LOCAL||get32(tx+30)!=PEER)return 0;
    if(proto==1)return tx[34]==8?waiting==2:tx[34]==0&&echo_enabled;
    if(proto==6)return tcp_allowed(dst)&&tcp_find(src,dst)!=0;
    if(proto!=17)return 0;
    if(src==UDP_ECHO)return echo_enabled;
    if(src==UDP_LOCAL)return waiting==3&&dst==UDP_PEER;
    if(src==DNS_PORT)return waiting==4&&dst==53;
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner&&sockets[i].port==src&&dst==UDP_PEER)return 1;
    return 0;
}
static int send(unsigned n){
    if(!outbound(n)){filtered_out++;return 0;}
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
static uint8_t *ipv4_to(const uint8_t *dst,unsigned proto,unsigned n,uint32_t src,uint32_t target){
    eth(dst,0x800);uint8_t *p=tx+14;
    for(unsigned i=0;i<20;i++)p[i]=0;
    p[0]=0x45;put16(p+2,(uint16_t)(20+n));put16(p+4,++ip_id);
    put16(p+6,0x4000);p[8]=64;p[9]=(uint8_t)proto;
    put32(p+12,src);put32(p+16,target);put16(p+10,checksum(p,20));
    return p+20;
}
static uint8_t *ipv4(const uint8_t *dst,unsigned proto,unsigned n){return ipv4_to(dst,proto,n,LOCAL,PEER);}
static int icmp(const uint8_t *dst,const uint8_t *data,unsigned n,unsigned type){
    uint8_t *p=ipv4(dst,1,n);copy(p,data,n);
    p[0]=(uint8_t)type;p[2]=p[3]=0;put16(p+2,checksum(p,n));return send(34+n);
}
static int udp_to(const uint8_t *dst,unsigned src,unsigned dest,const uint8_t *data,unsigned n,uint32_t source,uint32_t target){
    uint8_t *p=ipv4_to(dst,17,8+n,source,target);
    put16(p,(uint16_t)src);put16(p+2,(uint16_t)dest);put16(p+4,(uint16_t)(8+n));put16(p+6,0);
    copy(p+8,data,n);uint16_t c=udp_sum(source,target,p,n+8);put16(p+6,c?c:0xffff);return send(42+n);
}
static int udp(const uint8_t *dst,unsigned src,unsigned dest,const uint8_t *data,unsigned n){
    return udp_to(dst,src,dest,data,n,LOCAL,PEER);
}
static int tcp_send(struct tcp_conn *t,unsigned flags,const uint8_t *data,unsigned n,uint32_t sequence){
    uint8_t *p=ipv4(peer_mac,6,20+n);
    for(unsigned i=0;i<20;i++)p[i]=0;
    put16(p,t->port);put16(p+2,(uint16_t)t->remote);put32(p+4,sequence);put32(p+8,t->rcv);
    p[12]=0x50;p[13]=(uint8_t)flags;put16(p+14,(uint16_t)(sizeof t->response-t->size));
    copy(p+20,data,n);
    put16(p+16,transport_sum(LOCAL,PEER,6,p,20+n));
    return send(54+n);
}
static int tcp_receive(struct tcp_conn *t,const uint8_t *l,unsigned n){
    if(t->state==TCP_IDLE||t->state==TCP_DONE||t->state==TCP_ERROR||
       n<20||get16(l)!=t->remote||get16(l+2)!=t->port||
       transport_sum(PEER,LOCAL,6,l,n))return 0;
    unsigned h=(l[12]>>4)*4,flags=l[13];
    if(h<20||h>n||(l[12]&15)||(flags&0xe0))return 0;
    unsigned payload=n-h;uint32_t s=get32(l+4),ack=get32(l+8);
    if(t->state==TCP_SYN){
        if(flags==0x14&&ack==t->snd){t->state=TCP_ERROR;return 1;}
        if(flags!=0x12||ack!=t->snd||payload)return 0;
        t->rcv=s+1;t->una=ack;t->state=TCP_EST;t->window=get16(l+14);
        if(!tcp_send(t,0x10,0,0,t->snd))t->state=TCP_ERROR;
        return 1;
    }
    if(s!=t->rcv){
        /* Duplicate/out-of-order data are not accepted; re-ACK expected sequence. */
        if(!(flags&4))(void)tcp_send(t,0x10,0,0,t->snd);
        return 0;
    }
    if(flags&4){t->state=TCP_ERROR;return 1;}
    if(!(flags&16)||(flags&2)||(uint32_t)(ack-t->una)>(uint32_t)(t->snd-t->una))return 0;
    t->una=ack;t->window=get16(l+14);
    if(t->peer_fin&&(payload||(flags&1)))return 0;
    if(payload>sizeof t->response-t->size){(void)tcp_send(t,0x10,0,0,t->snd);return 0;}
    copy(t->response+t->size,l+h,payload);t->size+=payload;t->rcv+=payload;
    if(flags&1){t->rcv++;t->peer_fin=1;}
    if(payload||(flags&1))(void)tcp_send(t,0x10,0,0,t->snd);
    if(t->local_fin&&t->peer_fin&&t->una==t->snd)t->state=TCP_DONE;
    return 1;
}
static const uint8_t dns_question[]={5,'g','h','o','s','t',4,'t','e','s','t',0,0,1,0,1};
static int dns_receive(const uint8_t *p,unsigned n){
    if(waiting!=4||n<12+sizeof dns_question+16||get16(p)!=dns_id||
       (get16(p+2)&0xf80f)!=0x8000||(get16(p+2)&0x0200)||get16(p+4)!=1||
       get16(p+6)!=1||!equal(p+12,dns_question,sizeof dns_question))return 0;
    const uint8_t *a=p+12+sizeof dns_question;
    if(get16(a)!=0xc00c||get16(a+2)!=1||get16(a+4)!=1||get16(a+10)!=4)return 0;
    dns_address=get32(a+12);dns_ok=1;matched=1;return 1;
}
static int dhcp_send(unsigned kind){
    uint8_t p[280]={0};
    p[0]=1;p[1]=1;p[2]=6;put32(p+4,dhcp_xid);put16(p+10,0x8000);
    copy(p+28,dev.mac,6);put32(p+236,0x63825363);
    unsigned i=240;p[i++]=53;p[i++]=1;p[i++]=(uint8_t)kind;
    if(kind==3){
        p[i++]=50;p[i++]=4;put32(p+i,dhcp_offer);i+=4;
        p[i++]=54;p[i++]=4;put32(p+i,PEER);i+=4;
    }
    p[i++]=55;p[i++]=3;p[i++]=1;p[i++]=3;p[i++]=6;p[i++]=255;
    return udp_to(broadcast,68,67,p,sizeof p,0,0xffffffffu);
}
static int dhcp_receive(const uint8_t *p,unsigned n){
    if(waiting!=5||n<241||p[0]!=2||p[1]!=1||p[2]!=6||get32(p+4)!=dhcp_xid||
       !equal(p+28,dev.mac,6)||get32(p+236)!=0x63825363)return 0;
    unsigned type=0,end=0;uint32_t server=0,mask=0;
    for(unsigned i=240;i<n;){
        unsigned k=p[i++];if(k==255){end=1;break;}if(!k)continue;
        if(i==n)return 0;
        unsigned len=p[i++];if(len>n-i)return 0;
        if(k==53){if(len!=1||type)return 0;type=p[i];}
        if(k==54){if(len!=4||server)return 0;server=get32(p+i);}
        if(k==1){if(len!=4||mask)return 0;mask=get32(p+i);}
        i+=len;
    }
    uint32_t offered=get32(p+16);
    if(!end||server!=PEER||mask!=0xffffff00u||(offered&0xffffff00u)!=(DEFAULT_LOCAL&0xffffff00u)||
       !(offered&255)||(offered&255)==255||offered==PEER)return 0;
    if(dhcp_state==1&&type==2){dhcp_offer=get32(p+16);matched=1;return 1;}
    if(dhcp_state==2&&type==5&&get32(p+16)==dhcp_offer){matched=1;return 1;}
    return 0;
}
static int socket_receive(const uint8_t *l,unsigned n){
    if(get16(l)!=UDP_PEER||n<=8||n-8>MAX_MSG)return 0;
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner&&sockets[i].port==get16(l+2)){
        struct socket_slot *s=&sockets[i];
        if(s->full||!s->armed)return 0;
        s->armed=0;
        s->length=n-8;copy(s->data,l+8,s->length);s->full=1;return 1;
    }
    return 0;
}
static int inbound(unsigned proto,const uint8_t *l,unsigned n){
    if(proto==1)return n>=8&&((l[0]==8&&echo_enabled)||(l[0]==0&&waiting==2));
    if(proto==6)return n>=20&&tcp_find(get16(l+2),get16(l))!=0;
    if(proto!=17||n<8)return 0;
    unsigned src=get16(l),dst=get16(l+2);
    if(dst==UDP_ECHO)return echo_enabled;
    if(dst==DNS_PORT)return waiting==4&&src==53;
    if(dst==UDP_LOCAL)return waiting==3&&src==UDP_PEER;
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner&&sockets[i].armed&&!sockets[i].full&&sockets[i].port==dst&&src==UDP_PEER)return 1;
    return 0;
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
        if(arp_known&&!equal(f+6,peer_mac,6)){filtered_in++;return;}
        if(op==1){(void)arp(2,f+6);}
        else if(waiting==1){copy(peer_mac,f+6,6);arp_known=1;arp_tick=timer_ticks;matched=1;}
        else filtered_in++;
        return;
    }
    if(type!=0x800||(!equal(f,dev.mac,6)&&!(waiting==5&&equal(f,broadcast,6)))||n<34){drops++;return;}
    const uint8_t *p=f+14;unsigned len=get16(p+2);
    if(p[0]!=0x45||len<20||len>n-14||len>1500||!p[8]||
       (get16(p+6)&0xbfff)||checksum(p,20)||get32(p+12)!=PEER||(get32(p+16)!=LOCAL&&!(waiting==5&&(get32(p+16)==0xffffffffu||(get32(p+16)&0xffffff00u)==(DEFAULT_LOCAL&0xffffff00u))))){drops++;return;}
    const uint8_t *l=p+20;unsigned size=len-20;
    if(waiting==5&&p[9]==17&&size>=8&&get16(l)==67&&get16(l+2)==68){
        if(get16(l+4)!=size||(get16(l+6)&&udp_sum(PEER,get32(p+16),l,size))||
           !dhcp_receive(l+8,size-8))drops++;
        return;
    }
    if(!equal(f,dev.mac,6)||get32(p+16)!=LOCAL){drops++;return;}
    if((arp_known&&!equal(f+6,peer_mac,6))||!inbound(p[9],l,size)){filtered_in++;drops++;return;}
    if(p[9]==1){
        if(size<8||size>8+MAX_MSG||l[1]||checksum(l,size)){drops++;return;}
        if(l[0]==8)(void)icmp(f+6,l,size,0);
        else if(l[0]==0&&waiting==2&&equal(f+6,peer_mac,6)&&get16(l+4)==0x4748&&
                get16(l+6)==seq&&size==8+expected_len&&equal(l+8,expected,expected_len))matched=1;
        else drops++;
    }else if(p[9]==17){
        if(size<8||size>512||get16(l+4)!=size||!get16(l)||
           (get16(l+6)&&udp_sum(PEER,LOCAL,l,size))){drops++;return;}
        if(get16(l+2)==UDP_ECHO&&size<=8+MAX_MSG)(void)udp(f+6,UDP_ECHO,get16(l),l+8,size-8);
        else if(get16(l)==53&&get16(l+2)==DNS_PORT&&equal(f+6,peer_mac,6)){
            if(!dns_receive(l+8,size-8))drops++;
        }else if(equal(f+6,peer_mac,6)&&socket_receive(l,size)){}
        else if(waiting==3&&equal(f+6,peer_mac,6)&&get16(l)==UDP_PEER&&get16(l+2)==UDP_LOCAL&&
                size==8+expected_len&&equal(l+8,expected,expected_len))matched=1;
        else drops++;
    }else if(p[9]==6&&equal(f+6,peer_mac,6)){struct tcp_conn *t=size>=20?tcp_find(get16(l+2),get16(l)):0;if(!t||!tcp_receive(t,l,size))drops++;}
    else drops++;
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
    unsigned n=0;while(n<=MAX_MSG&&s[n])n++;
    if(!n||n>MAX_MSG){serial("UDP message must be 1-96 bytes\r\n");return;}
    if(!begin())return;
    if(!resolve()){serial("ARP timeout\r\n");end();return;}
    copy(expected,(const uint8_t *)s,n);expected_len=n;matched=0;waiting=3;
    int ok=udp(peer_mac,UDP_LOCAL,UDP_PEER,expected,n)&&wait(100);
    serial(ok?"UDP echo reply: ":"UDP timeout\r\n");
    if(ok){console_text(expected,n);serial("\r\n");}end();
}
static void ip_print(uint32_t ip);
void net_status(void){
    serial(ready?"VirtIO network: active\r\n":"VirtIO network: unavailable\r\n");
    if(ready){serial("IPv4: ");ip_print(local);serial("/24 peer 10.0.2.2\r\n");}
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
    if(udp_sum(LOCAL,PEER,u,sizeof u))return 0;
    uint8_t t[20]={0x9c,0x40,0,80,0,0,0,1,0,0,0,0,0x50,2,2,0,0,0,0,0};
    put16(t+16,transport_sum(LOCAL,PEER,6,t,sizeof t));
    return transport_sum(LOCAL,PEER,6,t,sizeof t)==0;
}

void net_dhcp(void){
    if(!begin())return;
    dhcp_xid++;dhcp_state=1;matched=0;waiting=5;
    int ok=dhcp_send(1)&&wait(100);
    if(ok){dhcp_state=2;matched=0;ok=dhcp_send(3)&&wait(100);}
    if(ok){local=dhcp_offer;arp_known=0;serial("DHCP ACK: ");ip_print(local);serial("/24\r\n");}
    else serial("DHCP timeout or unsupported lease\r\n");
    dhcp_state=0;end();
}
static void ip_print(uint32_t ip){
    for(unsigned i=0;i<4;i++){if(i)serial(".");console_number((ip>>(24-i*8))&255);}
}
void net_dns(void){
    if(!begin())return;
    if(!resolve()){serial("ARP timeout\r\n");end();return;}
    uint8_t p[12+sizeof dns_question]={0};
    put16(p,++dns_id);put16(p+2,0x0100);put16(p+4,1);copy(p+12,dns_question,sizeof dns_question);
    waiting=4;matched=dns_ok=0;
    if(udp(peer_mac,DNS_PORT,53,p,sizeof p)&&wait(100)&&dns_ok){
        serial("DNS ghost.test = ");ip_print(dns_address);serial("\r\n");
    }else serial("DNS timeout or invalid answer\r\n");
    end();
}
static int tcp_wait(unsigned phase,unsigned ticks){
    uint64_t start=timer_ticks;
    while(ready&&http_conn.state!=TCP_ERROR&&timer_ticks-start<ticks){
        if(phase==0&&http_conn.state==TCP_EST)return 1;
        if(phase==1&&http_conn.peer_fin&&http_conn.una==http_conn.snd)return 1;
        if(phase==2&&http_conn.state==TCP_DONE)return 1;
        net_poll();hal_irq_window();
    }
    return 0;
}
void net_http(void){
    static const uint8_t request[]="GET / HTTP/1.0\r\nHost: ghost.test\r\nConnection: close\r\n\r\n";
    if(!begin())return;
    if(!resolve()){serial("ARP timeout\r\n");end();return;}
    http_conn=(struct tcp_conn){0};http_conn.state=TCP_SYN;http_conn.port=42000+(tcp_serial+1)%1000;http_conn.remote=80;
    http_conn.snd=0x47480000u+(++tcp_serial)*1024u+(uint32_t)timer_ticks;http_conn.una=http_conn.snd;http_conn.snd++;
    int ok=tcp_send(&http_conn,2,0,0,http_conn.una)&&tcp_wait(0,50);
    if(!ok&&ready&&http_conn.state==TCP_SYN)ok=tcp_send(&http_conn,2,0,0,http_conn.una)&&tcp_wait(0,50);
    if(ok){
        uint32_t first=http_conn.snd;http_conn.snd+=sizeof request-1;
        ok=tcp_send(&http_conn,0x18,request,sizeof request-1,first)&&tcp_wait(1,100);
    }
    if(ok){uint32_t first=http_conn.snd++;http_conn.local_fin=1;http_conn.state=TCP_FIN;ok=tcp_send(&http_conn,0x11,0,0,first)&&tcp_wait(2,100);}
    if(ok&&http_conn.size>=12&&equal(http_conn.response,(const uint8_t *)"HTTP/1.",7)){
        serial("HTTP response:\r\n");console_text(http_conn.response,http_conn.size);serial("\r\n");
    }else serial("HTTP connection failed or timed out\r\n");
    http_conn=(struct tcp_conn){0};end();
}
static unsigned socket_count(void){unsigned n=0;for(unsigned i=0;i<4;i++)n+=!!streams[i].owner+!!sockets[i].owner;return n;}
static int socket_open(struct process *p){
    if(!(p->net_allowed&1)||!p->pid)return -13;
    if(next_socket>1000u||socket_count()>=4)return -28;
    for(unsigned i=0;i<SOCKS;i++)if(!sockets[i].owner){
        unsigned handle=next_socket++;
        sockets[i]=(struct socket_slot){.owner=p->pid,.handle=handle,.port=41000+((handle-1)%1000u)};
        return (int)sockets[i].handle;
    }
    return -28;
}
/* Stream sockets: nonblocking connect/send/receive/shutdown. Only
 * approved peer ports, one unacknowledged segment, bounded retransmits. */
static int stream_open(struct process *p){
    if(!(p->net_allowed&2)||!p->pid)return -13;
    if(next_socket>1000||socket_count()>=4)return -28;
    for(unsigned i=0;i<4;i++)if(!streams[i].owner){
        unsigned h=next_socket++;
        streams[i]=(struct tcp_conn){.owner=p->pid,.handle=h,.port=43000+h};
        return (int)h;
    }
    return -28;
}
static int ensure_arp(void){
    if(arp_known&&timer_ticks-arp_tick<6000){waiting=0;return 1;}
    if(waiting!=1||timer_ticks-socket_arp_tick>=20){
        arp_known=0;waiting=1;matched=0;socket_arp_tick=timer_ticks;
        if(!arp(1,broadcast))return -5;
    }
    return -11;
}
static void stream_tick(struct tcp_conn *t){
    if(t->state==TCP_SYN||((t->state==TCP_EST||t->state==TCP_FIN)&&t->una!=t->snd)){
        if((int64_t)(timer_ticks-t->deadline)<0)return;
        if(t->retries++>=2){t->state=TCP_ERROR;return;}
        unsigned flags=t->state==TCP_SYN?2:t->state==TCP_FIN?0x11:0x18;
        unsigned len=flags==0x18?t->retry_len:0;
        uint32_t seq=flags==2||flags==0x11?t->snd-1:t->retry_seq;
        unsigned offset=0;
        if(flags==0x18){offset=(unsigned)(t->una-t->retry_seq);if(offset>len){t->state=TCP_ERROR;return;}len-=offset;seq=t->una;}
        if(!tcp_send(t,flags,t->retry+offset,len,seq))t->state=TCP_ERROR;
        t->deadline=timer_ticks+20;
    }
}
static int64_t stream_call(struct process *p,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    if(!(p->net_allowed&2))return -13;
    if(n==34)return ready?stream_open(p):-19;
    struct tcp_conn *t=0;
    for(unsigned i=0;i<4;i++)if(streams[i].owner&&streams[i].handle==a){t=&streams[i];break;}
    if(!t)return -9;
    if(t->owner!=p->pid)return -13;
    if(n==39){*t=(struct tcp_conn){0};return 0;}
    if(!ready)return -19;
    if(n==35&&(!tcp_allowed((unsigned)b)||b>65535)){filtered_out++;return -13;}
    if((n==36||n==37)&&(!c||c>96))return -22;
    if((n==36||n==37)&&!user_access(p,b,c,n==37))return -14;
    net_poll();if(!ready)return -19;stream_tick(t);
    if(t->state==TCP_ERROR)return -104;
    if(n==35){
        if(t->state==TCP_EST)return t->remote==b?0:-22;
        if(t->state==TCP_SYN)return t->remote==b?-11:-22;
        if(t->state!=TCP_IDLE)return -22;
        int r=ensure_arp();if(r!=1)return r;
        t->remote=(unsigned)b;t->state=TCP_SYN;
        t->snd=0x47500000u+t->handle*1024u+(uint32_t)timer_ticks;t->una=t->snd++;
        t->deadline=timer_ticks+20;t->retries=0;
        if(!tcp_send(t,2,0,0,t->una)){t->state=TCP_ERROR;return -5;}
        return -11;
    }
    if(n==37){
        if(t->size){
            unsigned count=t->size<c?t->size:(unsigned)c;
            if(!paging_copy_to(b,t->response,count))return -14;
            for(unsigned i=count;i<t->size;i++)t->response[i-count]=t->response[i];
            t->size-=count;
            if(t->state!=TCP_DONE)(void)tcp_send(t,0x10,0,0,t->snd);
            return count;
        }
        return t->peer_fin?0:-11;
    }
    if(n==38){
        if(t->state==TCP_DONE)return 0;
        if(t->state==TCP_FIN)return -11;
        if(t->state!=TCP_EST)return -107;
        if(t->una!=t->snd)return -11;
        t->state=TCP_FIN;t->local_fin=1;t->retries=0;t->deadline=timer_ticks+20;
        uint32_t seq=t->snd++;
        if(!tcp_send(t,0x11,0,0,seq)){t->state=TCP_ERROR;return -5;}
        return -11;
    }
    if(n==36){
        if(t->state!=TCP_EST)return -107;
        if(t->una!=t->snd||c>t->window)return -11;
        if(!paging_copy_from(t->retry,b,c))return -14;
        t->retry_seq=t->snd;t->retry_len=(unsigned)c;t->snd+=(unsigned)c;
        t->deadline=timer_ticks+20;t->retries=0;
        if(!tcp_send(t,0x18,t->retry,(unsigned)c,t->retry_seq)){t->state=TCP_ERROR;return -5;}
        return (int64_t)c;
    }
    return -38;
}
void net_firewall(unsigned mode){
    if(mode<2)echo_enabled=mode;
    serial(echo_enabled?"firewall: default deny; lab echo enabled\r\n":"firewall: default deny; lab echo disabled\r\n");
    serial("Filtered inbound: ");console_number(filtered_in);
    serial("\r\nFiltered outbound: ");console_number(filtered_out);serial("\r\n");
}
void net_finish(struct process *p){
    if(!p->pid)return;
    for(unsigned i=0;i<4;i++)if(streams[i].owner==p->pid)streams[i]=(struct tcp_conn){0};
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner==p->pid)sockets[i]=(struct socket_slot){0};
    if(!socket_count()&&waiting==1)waiting=0;
}
int64_t net_call(struct process *p,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    if(n>=34&&n<=39)return stream_call(p,n,a,b,c);
    if(!(p->net_allowed&1))return -13;
    if(n==30)return ready?socket_open(p):-19;
    struct socket_slot *s=0;
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner&&sockets[i].handle==a){s=&sockets[i];break;}
    if(!s)return -9;
    if(s->owner!=p->pid)return -13;
    if(n==33){*s=(struct socket_slot){0};return 0;}
    if(!ready)return -19;
    if(!c||c>MAX_MSG)return -22;
    if(!user_access(p,b,c,n==32))return -14;
    net_poll();
    if(!ready)return -19;
    if(n==31){
        if(!arp_known||timer_ticks-arp_tick>=6000){
            if(waiting!=1||timer_ticks-socket_arp_tick>=20){
                arp_known=0;waiting=1;matched=0;socket_arp_tick=timer_ticks;
                if(!arp(1,broadcast))return -5;
            }
            return -11;
        }
        waiting=0;
        if(s->armed||s->full)return -11;
        uint8_t buf[MAX_MSG];if(!paging_copy_from(buf,b,c))return -14;
        if(!udp(peer_mac,s->port,UDP_PEER,buf,(unsigned)c))return -5;
        s->armed=1;return (int64_t)c;
    }
    if(n==32){
        if(!s->full)return -11;
        if(c<s->length)return -90;
        if(!paging_copy_to(b,s->data,s->length))return -14;
        unsigned len=s->length;s->length=s->full=0;
        return len;
    }
    return -38;
}
int net_socket_test(void){
    struct process a={.pid=111,.net_allowed=1},b={.pid=222};
    unsigned old=ready;
    if(socket_open(&b)!=-13)return 0;
    int x=socket_open(&a);if(x<=0)return 0;
    b.net_allowed=1;int y=socket_open(&b);
    if(y<=x||sockets[0].owner!=111||sockets[1].owner!=222)return 0;
    /* No NIC operations in this test: only descriptor table calls. */
    ready=1;
    if(net_call(&b,33,(uint64_t)x,0,0)!=-13||
       net_call(&a,33,(uint64_t)y,0,0)!=-13||
       net_call(&a,33,0,0,0)!=-9)return 0;
    int z=socket_open(&a),w=socket_open(&b);
    if(z<=y||w<=z||socket_open(&a)!=-28)return 0;
    if(net_call(&a,33,(uint64_t)x,0,0)||net_call(&a,33,(uint64_t)x,0,0)!=-9)return 0;
    int again=socket_open(&a);if(again<=w)return 0;
    net_finish(&a);
    if(sockets[0].owner||sockets[1].owner!=222||sockets[2].owner||sockets[3].owner!=222)return 0;
    net_finish(&b);ready=old;
    for(unsigned i=0;i<SOCKS;i++)if(sockets[i].owner)return 0;
    next_socket=1;
    if(inbound(1,(const uint8_t[]){8,0,0,0,0,0,0,0},8))return 0;
    if(inbound(17,(const uint8_t[]){0,1,0x23,0x29,0,8,0,0},8))return 0;
    a.net_allowed=3;
    int stream=stream_open(&a);
    if(stream<=0||stream_call(&b,39,(uint64_t)stream,0,0)!=-13)return 0;
    int u=socket_open(&a),v=socket_open(&a),w2=stream_open(&a);
    if(u<=stream||v<=u||w2<=v||socket_open(&a)!=-28||stream_open(&a)!=-28)return 0;
    b.net_allowed=2;
    if(stream_call(&b,39,(uint64_t)stream,0,0)!=-13)return 0;
    net_finish(&a);
    if(stream_call(&a,39,(uint64_t)stream,0,0)!=-9)return 0;
    next_socket=1;return 1;
}
