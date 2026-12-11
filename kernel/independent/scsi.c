#include "scsi.h"
static bulk_io transfer;
static uint64_t capacity;
static uint32_t tag;
static uint8_t cbw[31],csw[13];
static uint32_t le(const uint8_t *p){return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint32_t be(const uint8_t *p){return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];}
static void put(uint8_t *p,uint32_t v){for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(8*i));}
static void clear(uint8_t *p,unsigned n){for(unsigned i=0;i<n;i++)p[i]=0;}
int usb_bulk_parse(const uint8_t *p,unsigned n,struct usb_bulk_disk *out){
    if(n<9||p[0]!=9||p[1]!=2||(p[2]|((unsigned)p[3]<<8))!=n||p[4]!=1||!p[5])return 0;
    struct usb_bulk_disk d={.configuration=p[5]};
    unsigned interfaces=0;
    for(unsigned i=9;i<n;){
        if(n-i<2||p[i]<2||p[i]>n-i)return 0;
        unsigned len=p[i],type=p[i+1];
        if(type==4){
            if(len<9||interfaces++||p[i+3]||p[i+4]!=2||p[i+5]!=8||p[i+6]!=6||p[i+7]!=0x50)return 0;
            d.interface=p[i+2];
        }else if(type==5){
            if(!interfaces||len<7||p[i+3]!=2||(p[i+2]&0x70)||!(p[i+2]&15))return 0;
            unsigned m=p[i+4]|((unsigned)p[i+5]<<8),ep=(p[i+2]&15)*2;
            if(m!=8&&m!=16&&m!=32&&m!=64&&m!=512)return 0;
            if(p[i+2]&128){if(d.in)return 0;d.in=ep+1;d.in_packet=m;}
            else{if(d.out)return 0;d.out=ep;d.out_packet=m;}
        }
        i+=len;
    }
    if(interfaces!=1||!d.in||!d.out)return 0;
    *out=d;return 1;
}
static int command(const uint8_t *cdb,unsigned size,uint8_t *data,unsigned len){
    if(!transfer||!size||size>16||len>512)return -1;
    clear(cbw,sizeof cbw);clear(csw,sizeof csw);
    put(cbw,0x43425355);put(cbw+4,++tag);put(cbw+8,len);
    cbw[12]=len?128:0;cbw[14]=(uint8_t)size;
    for(unsigned i=0;i<size;i++)cbw[15+i]=cdb[i];
    if(transfer(0,cbw,31)!=31)goto fail;
    int n=len?transfer(1,data,len):0;
    if(n<0||(unsigned)n>len||transfer(1,csw,13)!=13||
       le(csw)!=0x53425355||le(csw+4)!=tag||le(csw+8)!=len-(unsigned)n||csw[12]>1)goto fail;
    if(csw[12])return 0;
    if((unsigned)n!=len)goto fail;
    return 1;
fail:
    scsi_detach();return -1;
}
void scsi_detach(void){capacity=0;transfer=0;}
int scsi_attach(bulk_io io){
    scsi_detach();transfer=io;
    uint8_t b[36], inquiry[6]={0x12,0,0,0,36,0},tur[6]={0},sense[6]={3,0,0,0,18,0},cap[10]={0x25};
    if(command(inquiry,6,b,36)!=1||(b[0]&31)!=0)goto fail;
    int r=command(tur,6,0,0);
    if(r==0){if(command(sense,6,b,18)!=1||command(tur,6,0,0)!=1)goto fail;}
    else if(r!=1)goto fail;
    if(command(cap,10,b,8)!=1||be(b+4)!=512||be(b)==0xffffffffu)goto fail;
    capacity=(uint64_t)be(b)+1;return 1;
fail:
    scsi_detach();return 0;
}
uint64_t scsi_capacity(void){return capacity;}
int scsi_read(uint64_t lba,uint8_t *data){
    if(lba>=capacity||!data)return 0;
    uint8_t c[10]={0x28,0,(uint8_t)(lba>>24),(uint8_t)(lba>>16),(uint8_t)(lba>>8),(uint8_t)lba,0,0,1,0};
    int r=command(c,10,data,512);
    if(r!=1){scsi_detach();return 0;}return 1;
}
int scsi_test(void){
    uint8_t b[]={9,2,32,0,1,1,0,128,50,9,4,0,0,2,8,6,0x50,0,7,5,0x81,2,0,2,0,7,5,2,2,0,2,0};
    struct usb_bulk_disk d;
    if(!usb_bulk_parse(b,sizeof b,&d)||d.in!=3||d.out!=4||d.in_packet!=512)return 0;
    b[27]=0x82;if(usb_bulk_parse(b,sizeof b,&d))return 0;
    b[27]=2;b[16]=0x62;if(usb_bulk_parse(b,sizeof b,&d))return 0;
    return 1;
}
