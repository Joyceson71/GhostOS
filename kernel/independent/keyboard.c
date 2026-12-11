#include "keyboard.h"
#include "hal.h"
#include "timer.h"
#include "mouse.h"
#define QUEUE 256u
static uint8_t queue[QUEUE];
static unsigned head,tail,drops,enabled;
static uint64_t irqs,aux_irqs;
static unsigned aux_enabled;
static unsigned usb_active,usb_mouse_active;
static unsigned shift,ctrl,caps,caps_down,extended,skip;
static const char normal[128]={
    [1]=27,[2]='1',[3]='2',[4]='3',[5]='4',[6]='5',[7]='6',[8]='7',[9]='8',[10]='9',[11]='0',
    [12]='-',[13]='=',[14]=8,[15]=9,[16]='q',[17]='w',[18]='e',[19]='r',[20]='t',[21]='y',[22]='u',[23]='i',[24]='o',[25]='p',
    [26]='[',[27]=']',[28]='\r',[30]='a',[31]='s',[32]='d',[33]='f',[34]='g',[35]='h',[36]='j',[37]='k',[38]='l',[39]=';',[40]='\'',[41]='\x60',
    [43]='\\',[44]='z',[45]='x',[46]='c',[47]='v',[48]='b',[49]='n',[50]='m',[51]=',',[52]='.',[53]='/',[57]=' '
};
static const char upper[128]={
    [2]='!',[3]='@',[4]='#',[5]='$',[6]='%',[7]='^',[8]='&',[9]='*',[10]='(',[11]=')',
    [12]='_',[13]='+',[26]='{',[27]='}',[39]=':',[40]='"',[41]='~',[43]='|',[51]='<',[52]='>',[53]='?'
};
static void enqueue(uint8_t c){
    unsigned next=(head+1)%QUEUE;
    if(next==tail){drops++;return;}
    queue[head]=c;head=next;
}
static void decode(uint8_t scan){
    if(skip){skip--;return;}
    if(scan==0xe1){skip=5;return;}
    if(scan==0xe0){extended=1;return;}
    unsigned code=scan&127,release=scan&128,e=extended;extended=0;
    if(!e&&(code==42||code==54)){
        unsigned bit=code==42?1:2;if(release)shift&=~bit;else shift|=bit;return;
    }
    if(code==29){unsigned bit=e?2:1;if(release)ctrl&=~bit;else ctrl|=bit;return;}
    if(!e&&code==58){
        if(release)caps_down=0;else if(!caps_down){caps^=1;caps_down=1;}return;
    }
    if(release)return;
    if(e){if(code==28)enqueue('\r');return;}
    unsigned c=(uint8_t)normal[code];
    if(c>='a'&&c<='z'){
        if(ctrl)c=c-'a'+1;
        else if(!!shift!=caps)c=c-'a'+'A';
    }else if(shift&&upper[code])c=(uint8_t)upper[code];
    if(c)enqueue((uint8_t)c);
}
int keyboard_get(uint8_t *out){
    if(head==tail)return 0;
    *out=queue[tail];tail=(tail+1)%QUEUE;return 1;
}
unsigned keyboard_drops(void){return drops;}
uint64_t keyboard_irqs(void){return irqs;}
int keyboard_ready(void){return enabled!=0;}
static int input_clear(void){
    unsigned n=100000;
    while((hal_in8(0x64)&2)&&--n){}
    return n!=0;
}
static int command(uint8_t c){if(!input_clear())return 0;hal_out8(0x64,c);return 1;}
static int data(uint8_t c){if(!input_clear())return 0;hal_out8(0x60,c);return 1;}
static int reply(uint8_t *v){
    for(unsigned n=0;n<100000;n++){
        uint8_t s=hal_in8(0x64);
        if(s&1){uint8_t c=hal_in8(0x60);if(!(s&0xe0)){*v=c;return 1;}}
    }
    return 0;
}
static int ack(uint8_t c){
    uint8_t v;
    for(unsigned i=0;i<3;i++){
        if(!data(c)||!reply(&v))return 0;
        if(v==0xfa)return 1;
        if(v!=0xfe)return 0;
    }
    return 0;
}
int keyboard_init(void){
    if(enabled)return 1;
    if(!command(0xad)||!command(0xa7))return 0;
    for(unsigned n=0;n<32&&(hal_in8(0x64)&1);n++)(void)hal_in8(0x60);
    uint8_t cfg;
    if(!command(0x20)||!reply(&cfg))return 0;
    /* Disable both interrupt bits, select translated set 1, first port clock on. */
    cfg=(uint8_t)((cfg&~0x13u)|0x40u);
    if(!command(0x60)||!data(cfg)||!command(0xae))return 0;
    if(!ack(0xf5)||!ack(0xf0)||!ack(2)||!ack(0xf4))return 0;
    if(!command(0x60)||!data(cfg|1)||!pic_keyboard_enable())return 0;
    enabled=1;return 1;
}
static void drain(void){
    for(unsigned i=0;i<32;i++){
        uint8_t s=hal_in8(0x64);
        if(!(s&1))break;
        uint8_t c=hal_in8(0x60);
        if(s&0xc0)continue;
        if(s&0x20){if(aux_enabled&&!usb_mouse_active)mouse_decode(c);}
        else if(enabled&&!usb_active)decode(c);
    }
}
void keyboard_interrupt(void){irqs++;drain();hal_out8(0x20,0x20);}
void mouse_interrupt(void){aux_irqs++;drain();hal_out8(0xa0,0x20);hal_out8(0x20,0x20);}
uint64_t mouse_irqs(void){return aux_irqs;}
int mouse_ready(void){return aux_enabled!=0;}
static int aux_ack(uint8_t c){
    for(unsigned retry=0;retry<3;retry++){
        if(!command(0xd4)||!data(c))return 0;
        for(unsigned i=0;i<100000;i++){
            uint8_t s=hal_in8(0x64);
            if(!(s&1))continue;
            uint8_t v=hal_in8(0x60);
            if(s&0xc0)continue;
            if(!(s&0x20)){if(enabled)decode(v);continue;}
            if(v==0xfa)return 1;
            if(v==0xfe)break;
            return 0;
        }
    }
    return 0;
}
int mouse_init(void){
    if(aux_enabled)return 1;
    if(!enabled||!command(0xad))return 0;
    drain();
    uint8_t cfg;
    if(!command(0x20)||!reply(&cfg)){(void)command(0xae);return 0;}
    /* Enable second port, keep keyboard IRQ configuration, no aux IRQ until ACKs. */
    cfg=(uint8_t)(cfg&~0x22u);
    int ok=command(0x60)&&data(cfg)&&command(0xa8)&&aux_ack(0xf6)&&aux_ack(0xf4);
    if(ok)ok=command(0x60)&&data(cfg|2)&&pic_mouse_enable();
    if(!ok){(void)command(0xa7);(void)command(0x60);(void)data(cfg&~2u);}
    (void)command(0xae);
    aux_enabled=ok!=0;return ok;
}
int keyboard_test(void){
    const uint8_t scans[]={30,158,42,30,158,170,58,186,30,158,42,30,158,170,29,46,174,157,14,28,0xe0,0x48,0xe1,0x1d,0x45,0xe1,0x9d,0xc5};
    const uint8_t expect[]={'a','A','A','a',3,8,'\r'};
    for(unsigned i=0;i<sizeof scans;i++)decode(scans[i]);
    for(unsigned i=0;i<sizeof expect;i++){uint8_t c;if(!keyboard_get(&c)||c!=expect[i])return 0;}
    uint8_t c;if(keyboard_get(&c))return 0;
    for(unsigned i=0;i<QUEUE+4;i++)decode(30);
    if(drops!=5)return 0;
    for(unsigned i=0;i<QUEUE-1;i++)if(!keyboard_get(&c)||c!='A')return 0;
    if(keyboard_get(&c))return 0;
    head=tail=drops=shift=ctrl=caps=caps_down=extended=skip=0;
    return 1;
}

static uint8_t usb_previous[6];
static unsigned usb_caps;
void keyboard_usb_active(unsigned active){
    usb_active=active;usb_caps=0;
    shift=ctrl=caps_down=extended=skip=0;
    for(unsigned i=0;i<6;i++)usb_previous[i]=0;
}
static const uint8_t hid_scan[104]={
 [4]=30,[5]=48,[6]=46,[7]=32,[8]=18,[9]=33,[10]=34,[11]=35,[12]=23,[13]=36,[14]=37,[15]=38,[16]=50,
 [17]=49,[18]=24,[19]=25,[20]=16,[21]=19,[22]=31,[23]=20,[24]=22,[25]=47,[26]=17,[27]=45,[28]=21,[29]=44,
 [30]=2,[31]=3,[32]=4,[33]=5,[34]=6,[35]=7,[36]=8,[37]=9,[38]=10,[39]=11,
 [40]=28,[41]=1,[42]=14,[43]=15,[44]=57,[45]=12,[46]=13,[47]=26,[48]=27,[49]=43,
 [51]=39,[52]=40,[53]=41,[54]=51,[55]=52,[56]=53,[57]=58,[88]=28
};
void keyboard_usb_report(const uint8_t *p,unsigned n){
    if(n!=8||p[1])return;
    for(unsigned i=2;i<8;i++)if(p[i]&&p[i]<4)return; /* rollover */
    for(unsigned i=2;i<8;i++){
        unsigned k=p[i],known=0;
        if(k>=sizeof hid_scan||!hid_scan[k])continue;
        for(unsigned j=0;j<6;j++)if(usb_previous[j]==k)known=1;
        for(unsigned j=2;j<i;j++)if(p[j]==k)known=1;
        if(known)continue;
        if(k==57){usb_caps^=1;continue;}
        unsigned scan=hid_scan[k],c=(uint8_t)normal[scan];
        if(c>='a'&&c<='z'){
            if(p[0]&0x11)c=c-'a'+1;
            else if(!!(p[0]&0x22)!=usb_caps)c=c-'a'+'A';
        }else if((p[0]&0x22)&&upper[scan])c=(uint8_t)upper[scan];
        if(c)enqueue((uint8_t)c);
    }
    for(unsigned i=0;i<6;i++)usb_previous[i]=p[i+2];
}
int keyboard_usb_test(void){
    uint8_t a[8]={0,0,4},up[8]={0},b[8]={2,0,5},c[8]={1,0,6};
    keyboard_usb_active(1);
    keyboard_usb_report(a,8);keyboard_usb_report(a,8);
    keyboard_usb_report(up,8);keyboard_usb_report(b,8);keyboard_usb_report(c,8);
    uint8_t key;
    if(!keyboard_get(&key)||key!='a'||!keyboard_get(&key)||key!='B'||!keyboard_get(&key)||key!=3||keyboard_get(&key))return 0;
    keyboard_usb_active(0);return 1;
}
void keyboard_usb_mouse_active(unsigned active){usb_mouse_active=active;}
