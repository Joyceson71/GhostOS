#include "toolkit.h"
int64_t sys(uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    register uint64_t ax __asm__("rax")=n;
    __asm__ volatile("int $0x80":"+a"(ax):"D"(a),"S"(b),"d"(c):"memory","cc");
    return (int64_t)ax;
}
_Noreturn void quit(unsigned status){sys(2,status,0,0);for(;;)__asm__ volatile("ud2");}
void must(int ok){if(!ok)quit(1);}
unsigned slen(const char *s){unsigned n=0;while(s[n])n++;return n;}
void logmsg(const char *s){must(sys(21,(uintptr_t)s,slen(s),0)==slen(s));}
unsigned window(unsigned w,unsigned h,const char *title){
    char t[16];unsigned n=slen(title);for(unsigned i=0;i<16;i++)t[i]=i<n?title[i]:' ';
    int64_t r=sys(GUI_CREATE,w,h,(uintptr_t)t);must(r>0);return (unsigned)r;
}
void fill(unsigned id,unsigned x,unsigned y,unsigned w,unsigned h,unsigned rgb){
    struct gui_rect r={x,y,w,h,rgb};must(!sys(GUI_FILL,id,(uintptr_t)&r,0));
}
void label(unsigned id,unsigned x,unsigned y,const char *s,unsigned rgb){
    struct gui_text t={x,y,rgb,{0}};
    for(unsigned i=0;i<sizeof t.text&&s[i];i++)t.text[i]=s[i];
    if(t.text[0])must(!sys(GUI_TEXT,id,(uintptr_t)&t,0));
}
void button(unsigned id,unsigned x,unsigned y,unsigned w,const char *s,unsigned color){
    fill(id,x,y,w,28,color);label(id,x+6,y+7,s,INK);
}
void show(unsigned id){must(!sys(GUI_PRESENT,id,0,0));}
void next_event(unsigned id,struct gui_event *e){
    for(;;){
        int64_t r=sys(GUI_EVENT,id,(uintptr_t)e,0);must(r>=0);
        if(r)return;
        must(!sys(5,1,0,0));
    }
}
int clicked(const struct gui_event *e,unsigned *down,unsigned x,unsigned y,unsigned w,unsigned h){
    if(e->type==GUI_RESYNC||e->type==GUI_FOCUS){*down=0;return 0;}
    if(e->type!=GUI_POINTER)return 0;
    unsigned was=*down;*down=e->value&1;
    return *down&&!was&&e->x>=x&&e->x-x<w&&e->y>=y&&e->y-y<h;
}
int openfile(const char *path,unsigned flags){return (int)sys(12,(uintptr_t)path,slen(path),flags);}
int launch(unsigned app,const char *path){return (int)sys(28,app,(uintptr_t)path,path?slen(path):0);}
