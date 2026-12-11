#include "toolkit.h"
static volatile unsigned anchor=1;
static void paint(unsigned w,unsigned error){
    fill(w,0,0,300,150,BG);
    label(w,12,10,"GHOSTOS WORKSPACE",INK);
    button(w,12,42,250,"1 FILE MANAGER",ACCENT);
    button(w,12,78,250,"2 TEXT EDITOR",ACCENT);
    label(w,12,122,error?"LAUNCH FAILED":"SELECT AN APPLICATION",INK);show(w);
}
_Noreturn void app_main(void){
    must(anchor==1);
    unsigned w=window(300,150,"GHOST DESKTOP"),down=0;
    must(launch(99,0)==-22);
    paint(w,0);logmsg("workspace launcher ready\n");
    for(;;){
        struct gui_event e;next_event(w,&e);
        if(e.type==GUI_CLOSE)quit(0);
        unsigned app=0;
        int c=clicked(&e,&down,12,42,250,64);
        if(c)app=e.y<70?1:e.y>=78?2:0;
        if(e.type==GUI_KEY&&e.value=='1')app=1;
        if(e.type==GUI_KEY&&e.value=='2')app=2;
        if(app){
            int r=launch(app,app==2?"/tmp/note":0);
            paint(w,r<0);
            logmsg(r<0?"workspace launch rejected\n":"workspace application launched\n");
        }
    }
}
