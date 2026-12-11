#define GUI_CLIENT
#include "gui.h"
static volatile uint64_t anchor=0x47484f5354ULL;
static int64_t call(uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    register uint64_t ax __asm__("rax")=n;
    __asm__ volatile("int $0x80":"+a"(ax):"D"(a),"S"(b),"d"(c):"memory","cc");
    return (int64_t)ax;
}
static _Noreturn void leave(unsigned status){
    call(2,status,0,0);for(;;)__asm__ volatile("ud2");
}
static void check(int ok){if(!ok)leave(1);}
static void log(const char *s,unsigned n){check(call(21,(uintptr_t)s,n,0)==n);}
#define LOG(s) log(s,sizeof(s)-1)
static void paint(unsigned handle,unsigned role,unsigned toggle){
    struct gui_rect r={0,0,240,140,role?(toggle?0x9a4b63:0x286477):(toggle?0x29614d:0x6f409d)};
    check(!call(GUI_FILL,handle,(uintptr_t)&r,0));
    struct gui_text t={12,12,0xffffff,"RING 3 APPLICATION"};
    check(!call(GUI_TEXT,handle,(uintptr_t)&t,0));
    r=(struct gui_rect){12,60,140,40,0x1b1429};
    check(!call(GUI_FILL,handle,(uintptr_t)&r,0));
    t=(struct gui_text){22,73,0xffffff,"CLICK OR TYPE"};
    check(!call(GUI_TEXT,handle,(uintptr_t)&t,0));
    check(!call(GUI_PRESENT,handle,0,0));
}
_Noreturn void _start(uint64_t role){
    check(anchor==0x47484f5354ULL&&role<2);
    static const char titles[2][17]={"GHOST APP ONE   ","GHOST APP TWO   "};
    check(call(GUI_CREATE,UINT64_MAX,140,(uintptr_t)titles[role])==-22);
    check(call(GUI_CREATE,240,140,0x100000)==-14);
    if(role)check(!call(5,10,0,0));
    int64_t handle=call(GUI_CREATE,240,140,(uintptr_t)titles[role]);
    check(handle>0);
    struct gui_rect r={UINT32_MAX,0,1,1,0};
    check(call(GUI_FILL,handle,(uintptr_t)&r,0)==-22);
    check(call(GUI_FILL,handle,0x100000,0)==-14);
    check(call(GUI_EVENT,handle,0x40000000,0)==-14);
    if(role){
        /* Handle order is not a scheduling guarantee. Wait for a peer,
         * checking either adjacent monotonic handle. */
        uint64_t peer=0;
        for(unsigned i=0;i<100&&!peer;i++){
            if(call(GUI_PRESENT,handle-1,0,0)==-13)peer=(uint64_t)handle-1;
            else if(call(GUI_PRESENT,handle+1,0,0)==-13)peer=(uint64_t)handle+1;
            else check(!call(5,1,0,0));
        }
        check(peer!=0);
        check(call(GUI_DESTROY,peer,0,0)==-13);
        check(call(GUI_EVENT,peer,(uintptr_t)&r,0)==-13);
        LOG("gui ownership checks passed\n");
    }
    unsigned toggle=0,down=0;
    paint((unsigned)handle,(unsigned)role,toggle);
    if(role)LOG("gui app two ready\n");else LOG("gui app one ready\n");
    for(;;){
        struct gui_event e;
        int64_t n=call(GUI_EVENT,handle,(uintptr_t)&e,0);
        check(n>=0);
        if(!n){check(!call(5,1,0,0));continue;}
        if(e.type==GUI_CLOSE||(e.type==GUI_KEY&&e.value=='x')){
            check(!call(GUI_DESTROY,handle,0,0));
            check(call(GUI_PRESENT,handle,0,0)==-9);
            LOG("gui window destroyed\n");leave(0);
        }
        if(e.type==GUI_KEY&&e.value=='f'){
            LOG("gui app fault requested\n");__asm__ volatile("cli");
        }
        if(e.type==GUI_KEY&&e.value=='s'){
            r=(struct gui_rect){20,105,30,20,0xf4b34c};
            check(!call(GUI_FILL,handle,(uintptr_t)&r,0));
            LOG("gui staged update\n");
        }
        if(e.type==GUI_KEY&&e.value=='p'){
            check(!call(GUI_PRESENT,handle,0,0));
            LOG("gui presented update\n");
        }
        if(e.type==GUI_RESYNC||e.type==GUI_FOCUS)down=0;
        unsigned click=e.type==GUI_POINTER&&(e.value&1)&&!down;
        if(e.type==GUI_POINTER)down=e.value&1;
        if(click||(e.type==GUI_KEY&&e.value=='a')){
            toggle^=1;paint((unsigned)handle,(unsigned)role,toggle);
            if(role)LOG("gui app two event\n");else LOG("gui app one event\n");
        }
    }
}
