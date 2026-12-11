#include "wm.h"
#include "graphics.h"
#include "console.h"
#define WINDOWS 2
struct window {
    int x,y,w,h;
    unsigned id,checked,level;
};
static struct window windows[WINDOWS];
static unsigned order[WINDOWS],focused,dragging;
static unsigned pressed,keys;
static int dx,dy;
static int sw,sh;
static struct mouse_state mouse;
static unsigned testing;
static int clamp(int v,int low,int high){return v<low?low:v>high?high:v;}
static int hit(int x,int y,int w,int h,int px,int py){
    return px>=x&&px<x+w&&py>=y&&py<y+h;
}
static void raise(unsigned id){
    if(focused!=id){
        focused=id;
        order[0]=1-id;order[1]=id;
        if(!testing)serial(id?"wm focus settings\r\n":"wm focus status\r\n");
    }
}
void wm_init(unsigned width,unsigned height,struct mouse_state initial){
    sw=(int)width;sh=(int)height;
    windows[0]=(struct window){40,76,340,240,0,0,0};
    windows[1]=(struct window){sw/2-60,sh/2-110,300,230,1,0,0};
    order[0]=0;order[1]=1;focused=1;dragging=WINDOWS;pressed=keys=0;
    mouse=initial;
}
void wm_resync(struct mouse_state state){
    mouse=state;dragging=WINDOWS;pressed=0;
}
void wm_mouse(struct mouse_state event){
    unsigned down=event.buttons&1,old=mouse.buttons&1;
    mouse=event;
    if(dragging<WINDOWS){
        struct window *w=&windows[dragging];
        if(down){
            w->x=clamp(mouse.x-dx,0,sw-w->w);
            w->y=clamp(mouse.y-dy,44,sh-40-w->h);
        }else{
            dragging=WINDOWS;
            if(!testing)serial("wm drag complete\r\n");
        }
        return;
    }
    if(!down){pressed=0;return;}
    if(old)return;
    for(int i=WINDOWS-1;i>=0;i--){
        unsigned id=order[i];struct window *w=&windows[id];
        if(!hit(w->x,w->y,w->w,w->h,mouse.x,mouse.y))continue;
        raise(id);
        int x=mouse.x-w->x,y=mouse.y-w->y;
        if(y<32){dragging=id;dx=x;dy=y;return;}
        if(id==1){
            if(hit(20,58,160,34,x,y)){
                w->checked^=1;pressed=1;
                if(!testing)serial(w->checked?"wm checkbox on\r\n":"wm checkbox off\r\n");
            }else if(hit(20,112,260,28,x,y)){
                w->level=(unsigned)clamp((x-20)/26,0,10);
                if(!testing)serial("wm slider changed\r\n");
            }else if(hit(20,166,160,40,x,y)){
                windows[0].checked^=1;
                if(!testing)serial("wm button activated\r\n");
            }
        }else if(hit(20,150,160,40,x,y)){
            w->checked^=1;
            if(!testing)serial("wm status toggled\r\n");
        }
        return;
    }
}
void wm_key(uint8_t key){
    if(key==9){raise(1-focused);return;}
    if(key==' '){
        windows[focused].checked^=1;
        if(!testing)serial("wm keyboard toggle\r\n");
    }else if(key>=32&&key<=126)keys++;
}
static void window_draw(unsigned id){
    struct window *w=&windows[id];
    int x=w->x,y=w->y;
    graphics_rect(x+5,y+5,w->w,w->h,0x08060e);
    graphics_rect(x,y,w->w,w->h,focused==id?0xa98ad9:0x504260);
    graphics_rect(x+2,y+2,w->w-4,w->h-4,0x21192d);
    graphics_rect(x+2,y+2,w->w-4,30,focused==id?0x65458c:0x423550);
    graphics_text(x+12,y+9,id?"SETTINGS":"SYSTEM STATUS",2,0xffffff);
    if(id==0){
        graphics_text(x+20,y+54,"GHOSTKERNEL 0.0.21",2,0xe6ddff);
        graphics_text(x+20,y+84,"NATIVE WINDOW MANAGER",2,0xb5a3d3);
        graphics_text(x+20,y+114,w->checked?"STATUS: ACTIVE":"STATUS: READY",2,0xe6ddff);
        graphics_rect(x+20,y+150,160,40,w->checked?0x29614d:0x6f409d);
        graphics_text(x+32,y+164,"TOGGLE",2,0xffffff);
    }else{
        graphics_rect(x+20,y+64,24,24,w->checked?0x29614d:0x6f409d);
        if(w->checked)graphics_text(x+26,y+69,"X",2,0xffffff);
        graphics_text(x+54,y+69,"ENABLE",2,0xe6ddff);
        graphics_text(x+20,y+98,"LEVEL",1,0xb5a3d3);
        graphics_rect(x+20,y+122,260,8,0x403450);
        graphics_rect(x+20,y+122,(int)(w->level*26),8,0xa98ad9);
        graphics_rect(x+20+(int)(w->level*26)-3,y+117,7,18,0xe6ddff);
        graphics_rect(x+20,y+166,160,40,pressed?0x8660b3:0x6f409d);
        graphics_text(x+32,y+180,"APPLY",2,0xffffff);
    }
}
void wm_draw(void){
    graphics_rect(0,0,sw,sh,0x130d20);
    graphics_rect(0,0,sw,44,0x251938);
    graphics_text(18,14,"GHOSTOS / NATIVE DESKTOP",2,0xe9deff);
    for(unsigned i=0;i<WINDOWS;i++)window_draw(order[i]);
    graphics_rect(0,sh-40,sw,40,0x251938);
    graphics_text(18,sh-29,"ESC EXIT / TAB FOCUS / SPACE TOGGLE",2,0xe9deff);
    for(int y=0;y<15;y++){
        int n=y<10?y+1:4;
        graphics_rect(mouse.x,mouse.y+y,n,1,0x0b0712);
        if(n>2)graphics_rect(mouse.x+1,mouse.y+y,n-2,1,0xffffff);
    }
}
int wm_test(void){
    testing=1;
    wm_init(800,600,(struct mouse_state){400,300,0,0});
    wm_mouse((struct mouse_state){60,90,1,1});
    if(focused!=0||dragging!=0||order[1]!=0)return 0;
    wm_mouse((struct mouse_state){790,590,1,2});
    if(windows[0].x!=460||windows[0].y!=320)return 0;
    wm_mouse((struct mouse_state){790,590,0,3});
    if(dragging!=WINDOWS)return 0;
    wm_key(9);
    if(focused!=1||order[1]!=1)return 0;
    wm_mouse((struct mouse_state){370,260,1,4});
    if(!windows[1].checked)return 0;
    wm_mouse((struct mouse_state){370,260,0,5});
    wm_mouse((struct mouse_state){490,314,1,6});
    if(windows[1].level!=5)return 0;
    wm_mouse((struct mouse_state){490,314,0,7});
    wm_mouse((struct mouse_state){390,375,1,8});
    if(!windows[0].checked)return 0;
    wm_resync((struct mouse_state){0,0,0,9});
    if(dragging!=WINDOWS||pressed)return 0;
    testing=0;return 1;
}
