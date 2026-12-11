#include "mouse.h"
static struct mouse_state state;
static unsigned width,height,index;
static uint8_t packet[3];
void mouse_configure(unsigned w,unsigned h){
    width=w;height=h;index=0;state=(struct mouse_state){(int)(w/2),(int)(h/2),0,0};
}
static int clamp(int n,unsigned bound){return n<0?0:(unsigned)n>=bound?(int)bound-1:n;}
void mouse_decode(uint8_t byte){
    if(!width||!height)return;
    if(!index&&!(byte&8))return;
    packet[index++]=byte;
    if(index!=3)return;
    index=0;
    if(packet[0]&0xc0)return;
    int dx=(int)packet[1]-((packet[0]&0x10)?256:0);
    int dy=(int)packet[2]-((packet[0]&0x20)?256:0);
    state.x=clamp(state.x+dx,width);state.y=clamp(state.y-dy,height);
    state.buttons=packet[0]&7;state.packets++;
}
struct mouse_state mouse_position(void){return state;}
int mouse_test(void){
    mouse_configure(640,480);
    const uint8_t data[]={0,0x29,10,0xfb,0x18,0x80,0,0xc8,0,0};
    for(unsigned i=0;i<sizeof data;i++)mouse_decode(data[i]);
    if(state.x!=202||state.y!=245||state.buttons||state.packets!=2)return 0;
    mouse_configure(10,10);
    mouse_decode(8);mouse_decode(127);mouse_decode(127);
    if(state.x!=9||state.y!=0)return 0;
    mouse_configure(0,0);return 1;
}
