#include "toolkit.h"
#define LIMIT 160u
static volatile unsigned anchor=3;
static char path[64],buf[LIMIT+1];
static unsigned used,changed;
static int fd;
static int load(void){
    fd=openfile(path,3);
    if(fd==-2)fd=openfile(path,7);
    if(fd<0)return 0;
    int n=(int)sys(14,(unsigned)fd,(uintptr_t)buf,LIMIT+1);
    if(n<0||n>(int)LIMIT)return 0;
    for(int i=0;i<n;i++)if(buf[i]!='\n'&&(buf[i]<32||buf[i]>126))return 0;
    used=(unsigned)n;return 1;
}
static void paint(unsigned w,const char *status){
    fill(w,0,0,320,200,BG);
    label(w,8,8,path,INK);
    button(w,8,30,112,"SAVE",changed?ACCENT:OK);
    label(w,130,37,changed?"MODIFIED":"SAVED",INK);
    fill(w,8,64,304,112,0x100c1b);
    char line[25];unsigned pos=0,row=0;
    for(unsigned i=0;i<=used&&row<7;i++){
        if(i==used||buf[i]=='\n'||pos==24){
            line[pos]=0;label(w,12,66+row*15,line,INK);row++;pos=0;
            if(i==used)break;
            if(buf[i]=='\n')continue;
        }
        line[pos++]=buf[i];
    }
    label(w,8,184,status,INK);show(w);
}
static int save(void){
    int r=(int)sys(29,(unsigned)fd,(uintptr_t)buf,used);
    if(r!=(int)used)return 0;
    changed=0;logmsg("editor saved\n");return 1;
}
_Noreturn void app_main(const char *arg){
    must(anchor==3&&arg);
    unsigned n=slen(arg);must(n&&n<sizeof path);
    for(unsigned i=0;i<=n;i++)path[i]=arg[i];
    unsigned w=window(320,200,"GHOST EDITOR"),down=0;
    if(!load()){logmsg("editor rejected nontext or oversized file\n");quit(1);}
    must(launch(1,0)==-13);
    paint(w,"CTRL-S TO SAVE");logmsg("editor ready\n");
    for(;;){
        struct gui_event e;next_event(w,&e);
        int c=clicked(&e,&down,8,30,112,28);
        if(e.type==GUI_CLOSE){
            if(changed){paint(w,"SAVE BEFORE CLOSING");continue;}
            quit(0);
        }
        if(c||(e.type==GUI_KEY&&e.value==19)){
            paint(w,save()?"SAVED TO RAMFS":"SAVE FAILED");continue;
        }
        if(e.type!=GUI_KEY)continue;
        unsigned k=e.value;
        if(k==8||k==127){if(used){used--;changed=1;}}
        else if(k==13||k==10||(k>=32&&k<=126)){
            if(used<LIMIT){buf[used++]=k==13?'\n':(char)k;changed=1;}
        }else continue;
        paint(w,"CTRL-S TO SAVE");
    }
}
