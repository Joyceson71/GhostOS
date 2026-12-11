#include "gui.h"
#include "graphics.h"
#include "process.h"
#include "user.h"
#include "console.h"
#define SLOTS 4
#define MAX_W 320u
#define MAX_H 200u
#define Q 16u
struct win {
    unsigned handle,pid,w,h;
    int x,y;
    char title[17];
    unsigned head,tail,drops;
    struct gui_event events[Q];
    uint32_t staged[MAX_W*MAX_H],shown[MAX_W*MAX_H];
};
static struct win wins[SLOTS];
static unsigned z[SLOTS],count,next_handle=1,active,dirty;
static int focus=-1,drag=-1,dx,dy;
static unsigned sw,sh;
static struct mouse_state mouse;
static int clamp(int v,int lo,int hi){return v<lo?lo:v>hi?hi:v;}
static int hit(int x,int y,int w,int h,int px,int py){return px>=x&&py>=y&&px<x+w&&py<y+h;}
static void enqueue(unsigned i,uint32_t type,uint32_t x,uint32_t y,uint32_t v){
    struct win *w=&wins[i];unsigned next=(w->head+1)%Q;
    if(next==w->tail){w->drops++;return;}
    w->events[w->head]=(struct gui_event){type,x,y,v};w->head=next;
}
static void set_focus(int i){
    if(i==focus)return;
    if(focus>=0)enqueue((unsigned)focus,GUI_FOCUS,0,0,0);
    focus=i;
    if(i>=0){
        unsigned pos=0;while(pos<count&&z[pos]!=(unsigned)i)pos++;
        if(pos==count)user_test_fault();
        for(;pos+1<count;pos++)z[pos]=z[pos+1];
        z[count-1]=(unsigned)i;enqueue((unsigned)i,GUI_FOCUS,0,0,1);
    }
    dirty=1;
}
static void remove_window(unsigned i){
    unsigned pos=0;while(pos<count&&z[pos]!=i)pos++;
    if(pos==count)user_test_fault();
    if(drag==(int)i)drag=-1;
    if(focus==(int)i)focus=-1;
    for(;pos+1<count;pos++)z[pos]=z[pos+1];
    count--;
    /* Scrub surfaces and metadata before slot reuse. */
    wins[i]=(struct win){0};
    if(focus<0&&count)set_focus((int)z[count-1]);
    dirty=1;
}
void gui_begin(unsigned w,unsigned h,struct mouse_state initial){
    if(active||count)user_test_fault();
    active=dirty=1;sw=w;sh=h;mouse=initial;focus=drag=-1;
}
void gui_end(void){if(count)user_test_fault();active=0;focus=drag=-1;}
unsigned gui_count(void){return count;}
void gui_finish(struct process *p){
    if(!p->pid)return;
    for(unsigned i=0;i<SLOTS;i++)if(wins[i].handle&&wins[i].pid==p->pid)remove_window(i);
}
static int find(uint64_t handle){
    for(unsigned i=0;i<SLOTS;i++)if(wins[i].handle&&wins[i].handle==handle)return (int)i;
    return -1;
}
static int create(unsigned pid,unsigned w,unsigned h,const char *title){
    if(!pid||w<80||w>MAX_W||h<48||h>MAX_H||w+4>sw||h+76>sh)return -22;
    if(count==SLOTS||next_handle>=INT32_MAX)return -28;
    unsigned i=0;
    while(i<SLOTS&&wins[i].handle)i++;
    struct win *v=&wins[i];
    v->pid=pid;v->handle=next_handle++;v->w=w;v->h=h;
    v->x=clamp(44+(int)count*180,0,(int)(sw-w-4));
    v->y=clamp(80+(int)count*90,44,(int)(sh-h-72));
    for(unsigned j=0;j<16;j++)v->title[j]=title[j];
    z[count++]=i;set_focus((int)i);return (int)v->handle;
}
static void copy_in(void *dst,uint64_t ptr,unsigned len){
    for(unsigned i=0;i<len;i++)((uint8_t *)dst)[i]=((const volatile uint8_t *)(uintptr_t)ptr)[i];
}
int64_t gui_call(struct process *p,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    if(!active||!p->gui_allowed)return -13;
    if(n==GUI_CREATE){
        if(a>MAX_W||b>MAX_H)return -22;
        if(!user_access(p,c,16,0))return -14;
        char title[16];copy_in(title,c,16);
        for(unsigned i=0;i<16;i++)if(title[i]<32||title[i]>126)return -22;
        return create(p->pid,(unsigned)a,(unsigned)b,title);
    }
    int i=find(a);
    if(i<0)return -9;
    struct win *w=&wins[i];
    if(w->pid!=p->pid)return -13;
    if(n==GUI_DESTROY){remove_window((unsigned)i);return 0;}
    if(n==GUI_PRESENT){
        for(unsigned j=0;j<w->w*w->h;j++)w->shown[j]=w->staged[j];
        dirty=1;return 0;
    }
    if(n==GUI_FILL){
        struct gui_rect r;
        if(!user_access(p,b,sizeof r,0))return -14;
        copy_in(&r,b,sizeof r);
        if(!r.w||!r.h||r.x>=w->w||r.y>=w->h||r.w>w->w-r.x||r.h>w->h-r.y||r.rgb>0xffffff)return -22;
        for(unsigned y=r.y;y<r.y+r.h;y++)for(unsigned x=r.x;x<r.x+r.w;x++)w->staged[y*w->w+x]=r.rgb;
        return 0;
    }
    if(n==GUI_TEXT){
        struct gui_text t;
        if(!user_access(p,b,sizeof t,0))return -14;
        copy_in(&t,b,sizeof t);
        unsigned len=0;
        while(len<sizeof t.text&&t.text[len]){
            if(t.text[len]<32||t.text[len]>126)return -22;
            len++;
        }
        if(!len||t.x>=w->w||t.y>=w->h||len*12>w->w-t.x||14>w->h-t.y||t.rgb>0xffffff)return -22;
        for(unsigned k=0;k<len;k++)for(unsigned y=0;y<7;y++){
            uint8_t bits=graphics_glyph(t.text[k],y);
            for(unsigned x=0;x<5;x++)if(bits&(16u>>x))
                for(unsigned yy=0;yy<2;yy++)for(unsigned xx=0;xx<2;xx++)
                    w->staged[(t.y+y*2+yy)*w->w+t.x+k*12+x*2+xx]=t.rgb;
        }
        return 0;
    }
    if(n==GUI_EVENT){
        if(!user_access(p,b,sizeof(struct gui_event),1))return -14;
        struct gui_event e;
        if(w->drops){w->drops=0;w->tail=w->head;e=(struct gui_event){GUI_RESYNC,0,0,focus==i};}
        else{
            if(w->head==w->tail)return 0;
            e=w->events[w->tail];w->tail=(w->tail+1)%Q;
        }
        for(unsigned j=0;j<sizeof e;j++)((volatile uint8_t *)(uintptr_t)b)[j]=((const uint8_t *)&e)[j];
        return 1;
    }
    return -38;
}
void gui_resync(struct mouse_state m){
    mouse=m;drag=-1;
    if(focus>=0)enqueue((unsigned)focus,GUI_RESYNC,0,0,1);
    dirty=1;
}
void gui_mouse(struct mouse_state event){
    unsigned old=mouse.buttons,down=event.buttons&1;
    mouse=event;dirty=1;
    if(drag>=0){
        struct win *w=&wins[drag];
        if(down){w->x=clamp(mouse.x-dx,0,(int)(sw-w->w-4));w->y=clamp(mouse.y-dy,44,(int)(sh-w->h-72));}
        else drag=-1;
        return;
    }
    for(unsigned pos=count;pos;pos--){
        unsigned i=z[pos-1];struct win *w=&wins[i];
        if(!hit(w->x,w->y,(int)w->w+4,(int)w->h+34,mouse.x,mouse.y))continue;
        int x=mouse.x-w->x,y=mouse.y-w->y;
        if(down&&!(old&1)){
            set_focus((int)i);
            if(y<32){
                if(x>=(int)w->w-22)enqueue(i,GUI_CLOSE,0,0,0);
                else{drag=(int)i;dx=x;dy=y;}
                return;
            }
        }
        if(focus==(int)i&&y>=32&&y<32+(int)w->h&&x>=2&&x<2+(int)w->w)
            enqueue(i,GUI_POINTER,(unsigned)(x-2),(unsigned)(y-32),event.buttons);
        return;
    }
}
void gui_key(uint8_t key){
    if(key==9&&count){set_focus((int)z[0]);return;}
    if(focus>=0)enqueue((unsigned)focus,GUI_KEY,0,0,key);
}
int gui_dirty(void){return dirty!=0;}
void gui_draw(void){
    dirty=0;
    graphics_rect(0,0,(int)sw,(int)sh,0x130d20);
    graphics_rect(0,0,(int)sw,44,0x251938);
    graphics_text(18,14,"GHOSTOS / USER APPLICATIONS",2,0xe9deff);
    for(unsigned j=0;j<count;j++){
        unsigned i=z[j];struct win *w=&wins[i];
        graphics_rect(w->x+5,w->y+5,(int)w->w+4,(int)w->h+34,0x08060e);
        graphics_rect(w->x,w->y,(int)w->w+4,(int)w->h+34,focus==(int)i?0xa98ad9:0x504260);
        graphics_rect(w->x+2,w->y+2,(int)w->w,30,focus==(int)i?0x65458c:0x423550);
        graphics_text(w->x+8,w->y+9,w->title,1,0xffffff);
        graphics_rect(w->x+(int)w->w-22,w->y+5,22,22,0x9b4260);
        graphics_text(w->x+(int)w->w-17,w->y+12,"X",1,0xffffff);
        graphics_blit(w->x+2,w->y+32,w->w,w->h,w->shown);
    }
    graphics_rect(0,(int)sh-40,(int)sw,40,0x251938);
    graphics_text(18,(int)sh-29,"ESC EXIT / TAB FOCUS / CLICK OR TYPE",2,0xe9deff);
    for(int y=0;y<15;y++)graphics_rect(mouse.x,mouse.y+y,y<10?y+1:4,1,0xffffff);
}
int gui_test(void){
    gui_begin(800,600,(struct mouse_state){400,300,0,0});
    static const char title[17]="TEST WINDOW     ";
    unsigned saved=next_handle;
    int a=create(101,80,48,title),b=create(102,320,200,title);
    if(a<=0||b<=0||count!=2||focus!=1||create(103,321,100,title)!=-22)return 0;
    for(unsigned j=0;j<Q;j++)enqueue(1,GUI_KEY,0,0,j);
    if(!wins[1].drops)return 0;
    gui_mouse((struct mouse_state){50,90,1,1});
    if(focus!=0||drag!=0)return 0;
    gui_mouse((struct mouse_state){799,599,1,2});
    if(wins[0].x!=716||wins[0].y!=480)return 0;
    gui_resync((struct mouse_state){0,0,0,3});
    if(drag!=-1)return 0;
    remove_window(0);remove_window(1);
    if(count||find((unsigned)a)>=0||find((unsigned)b)>=0)return 0;
    gui_end();next_handle=saved;return 1;
}
