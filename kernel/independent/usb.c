#include "usb.h"
#include "console.h"
#include "keyboard.h"
#include "mouse.h"
/* A bounded descriptor parser, no hub or alternate-interface support. */
int usb_parse(const uint8_t *p,unsigned n,struct usb_hid *out){
    if(n<9||p[0]!=9||p[1]!=2||((unsigned)p[2]|((unsigned)p[3]<<8))!=n||
       p[4]!=1||!p[5])return 0;
    struct usb_hid h={.configuration=p[5]};
    unsigned seen=0,hid=0,ep=0;
    for(unsigned i=9;i<n;){
        if(n-i<2||p[i]<2||p[i]>n-i)return 0;
        unsigned len=p[i],type=p[i+1];
        if(type==4){
            if(len<9||seen++||p[i+3]||p[i+4]!=1||p[i+5]!=3||p[i+6]!=1||
               (p[i+7]!=1&&p[i+7]!=2))return 0;
            h.interface=p[i+2];h.protocol=p[i+7];
        }else if(type==0x21){
            if(!seen||hid++||len<9)return 0;
        }else if(type==5){
            if(!seen||!hid||ep++||len<7||(p[i+2]&0xf0)!=0x80||!(p[i+2]&15)||
               (p[i+3]&3)!=3||p[i+5]||!p[i+4]||p[i+4]>64||!p[i+6])return 0;
            h.endpoint=(p[i+2]&15)*2+1;h.packet=p[i+4];h.interval=p[i+6];
        }
        i+=len;
    }
    if(seen!=1||hid!=1||ep!=1||h.packet<(h.protocol==1?8u:3u))return 0;
    *out=h;return 1;
}
int usb_test(void){
    uint8_t p[]={9,2,34,0,1,1,0,0x80,50,9,4,0,0,1,3,1,1,0,9,0x21,0x11,1,0,1,0x22,63,0,7,5,0x81,3,8,0,10};
    struct usb_hid h;
    if(!usb_parse(p,sizeof p,&h)||h.protocol!=1||h.endpoint!=3||h.packet!=8)return 0;
    p[16]=2;p[31]=4;if(!usb_parse(p,sizeof p,&h)||h.protocol!=2)return 0;
    p[27]=0;if(usb_parse(p,sizeof p,&h))return 0;
    p[27]=7;p[29]=1;if(usb_parse(p,sizeof p,&h))return 0;
    p[29]=0x81;p[32]=1;if(usb_parse(p,sizeof p,&h))return 0;
    return keyboard_usb_test();
}
