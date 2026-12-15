#include "graphics.h"
#include "paging.h"
#include "mouse.h"
#include "keyboard.h"
#include "console.h"
#include "hal.h"
#include "wm.h"
#include "gui.h"
#include "process.h"
#include "timer.h"
#include "memory.h"
#include "user.h"
#include <stddef.h>

static volatile uint8_t *fb;
static unsigned width,height,pitch,rpos,gpos,bpos;
static unsigned row,col,desktop;
/* Bounded 8 MiB software compositing surface, native pixel format. */
static uint32_t back[8*1024*1024/4] __attribute__((aligned(4096)));
#define MAX_COLS 160
#define MAX_ROWS 100
static char terminal[MAX_ROWS][MAX_COLS];
static const uint8_t font[36][7]={
 {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{14,17,16,16,16,17,14},
 {30,17,17,17,17,17,30},{31,16,16,30,16,16,31},{31,16,16,30,16,16,16},
 {14,17,16,23,17,17,15},{17,17,17,31,17,17,17},{14,4,4,4,4,4,14},
 {7,2,2,2,18,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
 {17,27,21,21,17,17,17},{17,25,21,19,17,17,17},{14,17,17,17,17,17,14},
 {30,17,17,30,16,16,16},{14,17,17,17,21,18,13},{30,17,17,30,20,18,17},
 {15,16,16,14,1,1,30},{31,4,4,4,4,4,4},{17,17,17,17,17,17,14},
 {17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
 {17,17,10,4,4,4,4},{31,1,2,4,8,16,31},
 {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},
 {30,1,1,14,1,1,30},{2,6,10,18,31,2,2},{31,16,16,30,1,1,30},
 {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},{14,17,17,14,17,17,14},
 {14,17,17,15,1,1,14}
};
static uint32_t color(uint32_t rgb){
    return (((rgb>>16)&255)<<rpos)|(((rgb>>8)&255)<<gpos)|((rgb&255)<<bpos);
}
void graphics_rect(int x,int y,int w,int h,uint32_t rgb){
    if(!fb||w<=0||h<=0)return;
    int x0=x<0?0:x,y0=y<0?0:y;
    int64_t right=(int64_t)x+w,bottom=(int64_t)y+h;
    int x1=right>(int64_t)width?(int)width:(int)right;
    int y1=bottom>(int64_t)height?(int)height:(int)bottom;
    if(x1>(int)width)x1=(int)width;
    if(y1>(int)height)y1=(int)height;
    if(x0>=x1||y0>=y1)return;
    uint32_t c=color(rgb);
    for(int j=y0;j<y1;j++){
        volatile uint32_t *p=desktop?back+(unsigned)j*width:(volatile uint32_t *)(fb+(unsigned)j*pitch);
        p+=x0;size_t count=(unsigned)(x1-x0);
        __asm__ volatile("cld; rep stosl":"+D"(p),"+c"(count):"a"(c):"memory","cc");
    }
}
uint8_t graphics_glyph(char c,unsigned y){
    if(c>='a'&&c<='z')c=(char)(c-'a'+'A');
    if(c>='A'&&c<='Z')return font[c-'A'][y];
    if(c>='0'&&c<='9')return font[26+c-'0'][y];
    switch(c){
    case ' ':return 0;
    case '.':return y==6?4:0;
    case ':':return y==2||y==5?4:0;
    case '-':return y==3?14:0;
    case '_':return y==6?31:0;
    case '/':return (uint8_t)(1u<<(y*4/6));
    case '>':return (uint8_t)(1u<<(y<4?4-y:y-2));
    case '<':return (uint8_t)(1u<<(y<4?y:6-y));
    case '!':return y<5||y==6?4:0;
    case '?':{static const uint8_t q[]={14,17,1,2,4,0,4};return q[y];}
    default:return y==0||y==6?31:17;
    }
}
void graphics_text(int x,int y,const char *s,unsigned scale,uint32_t rgb){
    for(;*s;s++,x+=(int)(6*scale))
        for(unsigned j=0;j<7;j++){
            uint8_t bits=graphics_glyph(*s,j);
            for(unsigned i=0;i<5;i++)if(bits&(16u>>i))
                graphics_rect(x+(int)(i*scale),y+(int)(j*scale),(int)scale,(int)scale,rgb);
        }
}
int graphics_ready(void){return fb!=0;}
unsigned graphics_width(void){return width;}
unsigned graphics_height(void){return height;}
static unsigned cols(void){unsigned n=width/12;return n>MAX_COLS?MAX_COLS:n;}
static unsigned rows(void){unsigned n=height/16;return n>MAX_ROWS?MAX_ROWS:n;}
static void cell(unsigned x,unsigned y,char c){
    char s[2]={c?c:' ',0};
    graphics_rect((int)(x*12),(int)(y*16),12,16,0x100c1b);
    graphics_text((int)(x*12),(int)(y*16),s,2,0xe6ddff);
}
static void terminal_clear(void){
    row=col=0;
    for(unsigned y=0;y<MAX_ROWS;y++)for(unsigned x=0;x<MAX_COLS;x++)terminal[y][x]=0;
    graphics_rect(0,0,(int)width,(int)height,0x100c1b);
}
void graphics_console(uint8_t c){
    if(!fb||desktop)return;
    if(c=='\r')col=0;
    else if(c=='\n'){col=0;row++;}
    else if(c==8){if(col)col--;}
    else if(c>=32&&c<=126){
        terminal[row][col]=(char)c;cell(col,row,(char)c);
        if(++col==cols()){col=0;row++;}
    }
    if(row>=rows()){
        row=rows()-1;
        for(unsigned y=0;y<row;y++)for(unsigned x=0;x<cols();x++)terminal[y][x]=terminal[y+1][x];
        for(unsigned x=0;x<cols();x++)terminal[row][x]=0;
        for(unsigned y=0;y<rows();y++)for(unsigned x=0;x<cols();x++)cell(x,y,terminal[y][x]);
    }
}
int graphics_init(uint32_t info){
    const uint8_t *p=(const uint8_t *)(uintptr_t)info;
    uint32_t total=*(const uint32_t *)p;
    const uint8_t *tag=0;
    for(unsigned off=8;off+8<=total;){
        const uint32_t *t=(const uint32_t *)(p+off);
        if(t[0]==8){if(tag)return 0;tag=p+off;}
        if(!t[0])break;
        off+=(t[1]+7)&~7u;
    }
    if(!tag)return 0;
    const uint32_t *t=(const uint32_t *)tag;
    if(t[1]<38||tag[28]!=32||tag[29]!=1||tag[33]!=8||tag[35]!=8||tag[37]!=8)return 0;
    unsigned w=t[5],h=t[6],stride=t[4],r=tag[32],g=tag[34],b=tag[36];
    if(w<640||w>1920||h<480||h>1200||stride<w*4||stride>8192||(stride&3)||
       r>24||g>24||b>24||(r&7)||(g&7)||(b&7)||r==g||r==b||g==b)return 0;
    uint64_t addr=*(const uint64_t *)(tag+8);
    uint64_t bytes=(uint64_t)stride*h;
    if(addr&3||addr>UINT64_MAX-bytes)return 0;
    /* Firmware framebuffer must not overlap RAM explicitly marked usable.
     * Compare complete mapped pages, not just visible pixels. */
    uint64_t first=addr&~UINT64_C(4095);
    if(addr+bytes>UINT64_MAX-4095)return 0;
    uint64_t end=(addr+bytes+4095)&~UINT64_C(4095);
    for(unsigned off=8;off+8<=total;){
        const uint32_t *m=(const uint32_t *)(p+off);
        if(!m[0])break;
        if(m[0]==6){
            if(m[1]<16||m[2]<24||(m[1]-16)%m[2])return 0;
            for(unsigned i=16;i<m[1];i+=m[2]){
                const uint8_t *e=p+off+i;
                const uint64_t *q=(const uint64_t *)e;
                if(*(const uint32_t *)(e+16)==1&&q[1]&&q[0]<end&&
                   (q[0]>=first||q[1]>first-q[0]))return 0;
            }
        }
        off+=(m[1]+7)&~7u;
    }
    uintptr_t mapped=paging_framebuffer(addr,bytes);
    if(!mapped)return 0;
    fb=(volatile uint8_t *)mapped;width=w;height=h;pitch=stride;rpos=r;gpos=g;bpos=b;
    terminal_clear();mouse_configure(w,h);return 1;
}

static void present(void){
    for(unsigned y=0;y<height;y++){
        volatile uint32_t *dst=(volatile uint32_t *)(fb+y*pitch);
        const uint32_t *src=back+y*width;
        size_t count=width;
        __asm__ volatile("cld; rep movsl":"+D"(dst),"+S"(src),"+c"(count)::"memory","cc");
    }
    hal_barrier();
}
int graphics_desktop(void){
    if(!fb||width*height>sizeof back/sizeof back[0])return 0;
    desktop=1;
    mouse_discard_events();
    wm_init(width,height,mouse_position());
    unsigned drops=mouse_event_drops();
    wm_draw();present();
    serial("desktop active - ESC or q to return\r\n");
    for(;;){
        uint8_t key;
        unsigned dirty=0;
        if(console_try_get(&key)){
            if(key==27||key=='q'||key=='Q'||key==3)break;
            wm_key(key);dirty=1;
        }
        if(mouse_event_drops()!=drops){
            drops=mouse_event_drops();
            mouse_discard_events();wm_resync(mouse_position());dirty=1;
        }
        struct mouse_state event;
        while(mouse_next_event(&event)){wm_mouse(event);dirty=1;}
        if(dirty){wm_draw();present();}
        hal_irq_window();
    }
    desktop=0;terminal_clear();
    serial("desktop closed\r\n");return 1;
}

void graphics_blit(int x,int y,unsigned w,unsigned h,const uint32_t *rgb){
    if(!desktop||x<0||y<0||(unsigned)x>=width||(unsigned)y>=height||
       w>width-(unsigned)x||h>height-(unsigned)y)return;
    for(unsigned j=0;j<h;j++)for(unsigned i=0;i<w;i++)
        back[((unsigned)y+j)*width+(unsigned)x+i]=color(rgb[j*w+i]);
}
static int graphical_session(const uint8_t *image,size_t size,int workspace){
    if(!fb||width*height>sizeof back/sizeof back[0])return 0;
    unsigned before=physical_available();
    if(!(workspace?process_workspace_begin(image,size):process_gui_begin(image,size)))return 0;
    desktop=1;mouse_discard_events();gui_begin(width,height,mouse_position());
    if(!timer_schedule_enable())user_test_fault();
    unsigned drops=mouse_event_drops();
    serial(workspace?"workspace session active - ESC to return\r\n":"gui session active - ESC to return\r\n");
    for(;;){
        uint8_t key;
        if(console_try_get(&key)){
            if(key==27||key==3)break;
            gui_key(key);
        }
        if(mouse_event_drops()!=drops){
            drops=mouse_event_drops();mouse_discard_events();gui_resync(mouse_position());
        }
        struct mouse_state event;
        while(mouse_next_event(&event))gui_mouse(event);
        unsigned live=process_gui_step();
        if(gui_dirty()){gui_draw();present();}
        if(!live)break;
        hal_irq_window();
    }
    if(!timer_schedule_disable())user_test_fault();
    process_gui_end();gui_end();
    if(physical_available()!=before)user_test_fault();
    desktop=0;terminal_clear();
    serial("gui session closed; pages reclaimed\r\n");return 1;
}

int graphics_apps(const uint8_t *image,size_t size){return graphical_session(image,size,0);}
int graphics_workspace(const uint8_t *image,size_t size){return graphical_session(image,size,1);}
