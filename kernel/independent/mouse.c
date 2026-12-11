#include "mouse.h"
static struct mouse_state state;
static unsigned width,height,index;
static uint8_t packet[3];
#define EVENTS 64u
static struct mouse_state events[EVENTS];
static unsigned head,tail,drops;
int mouse_next_event(struct mouse_state *event){
    if(head==tail)return 0;
    *event=events[tail];tail=(tail+1)%EVENTS;return 1;
}
void mouse_discard_events(void){tail=head;}
unsigned mouse_event_drops(void){return drops;}

void mouse_configure(unsigned w,unsigned h){
    width=w;height=h;index=head=tail=drops=0;state=(struct mouse_state){(int)(w/2),(int)(h/2),0,0};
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
    mouse_move(dx,-dy,packet[0]&7);
}
void mouse_move(int dx,int dy,unsigned buttons){
    if(!width||!height)return;
    state.x=clamp(state.x+dx,width);state.y=clamp(state.y+dy,height);
    state.buttons=buttons&7;state.packets++;
    unsigned next=(head+1)%EVENTS;
    if(next==tail)drops++;
    else{events[head]=state;head=next;}
}
struct mouse_state mouse_position(void){return state;}
int mouse_test(void){
    mouse_configure(640,480);
    const uint8_t data[]={0,0x29,10,0xfb,0x18,0x80,0,0xc8,0,0};
    for(unsigned i=0;i<sizeof data;i++)mouse_decode(data[i]);
    if(state.x!=202||state.y!=245||state.buttons||state.packets!=2)return 0;
    struct mouse_state event;
    if(!mouse_next_event(&event)||event.buttons!=1||event.x!=330||event.y!=245)return 0;
    if(!mouse_next_event(&event)||event.buttons||event.x!=202||mouse_next_event(&event))return 0;
    mouse_configure(10,10);
    mouse_decode(8);mouse_decode(127);mouse_decode(127);
    if(state.x!=9||state.y!=0)return 0;
    for(unsigned i=0;i<64;i++){mouse_decode(8);mouse_decode(0);mouse_decode(0);}
    if(mouse_event_drops()!=2)return 0;
    for(unsigned i=0;i<63;i++)if(!mouse_next_event(&event)||event.packets!=i+1)return 0;
    if(mouse_next_event(&event))return 0;
    mouse_configure(0,0);return 1;
}
