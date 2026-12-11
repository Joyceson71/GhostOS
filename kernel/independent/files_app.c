#include "toolkit.h"
struct dirent {uint8_t type;char name[31];};
static volatile unsigned anchor=2;
static char path[64]="/";
static struct dirent entries[16];
static unsigned total,page;
static int refresh(void){
    int fd=openfile(path,1);
    if(fd<0)return 0;
    total=0;page=0;
    while(total<16){
        int r=(int)sys(18,(unsigned)fd,(uintptr_t)&entries[total],32);
        if(r!=1)break;
        total++;
    }
    must(!sys(13,(unsigned)fd,0,0));return 1;
}
static void paint(unsigned w,unsigned err){
    fill(w,0,0,320,200,BG);
    label(w,8,8,path,INK);
    button(w,8,28,88,"UP",ACCENT);
    button(w,106,28,88,"NEXT",ACCENT);
    button(w,204,28,108,"REFRESH",ACCENT);
    for(unsigned i=0;i<5&&page+i<total;i++){
        struct dirent *e=&entries[page+i];
        char row[25]={0};row[0]=e->type==2?'D':'F';row[1]=' ';
        for(unsigned j=0;j<22&&e->name[j];j++)row[j+2]=e->name[j];
        fill(w,8,62+i*24,304,22,i%2?0x352448:0x2b223b);
        label(w,12,65+i*24,row,INK);
    }
    label(w,8,185,err?"OPEN FAILED":"CLICK OR 1-5 TO OPEN",INK);show(w);
}
static int select_entry(unsigned i){
    if(i>=total)return 0;
    char next[64];unsigned n=slen(path),len=slen(entries[i].name);
    if(n+len+(n>1)>63)return 0;
    for(unsigned j=0;j<n;j++)next[j]=path[j];
    if(n>1)next[n++]='/';
    for(unsigned j=0;j<=len;j++)next[n+j]=entries[i].name[j];
    if(entries[i].type==2){
        int fd=openfile(next,1);
        if(fd<0)return 0;
        int type=(int)sys(20,(unsigned)fd,0,0);must(!sys(13,(unsigned)fd,0,0));
        if(type!=2)return 0;
        for(unsigned j=0;j<=n+len;j++)path[j]=next[j];
        logmsg("files directory changed\n");return refresh();
    }
    int r=launch(2,next);
    logmsg(r<0?"files open rejected\n":"files editor launched\n");return r>=0;
}
_Noreturn void app_main(void){
    must(anchor==2);
    unsigned w=window(320,200,"GHOST FILES"),down=0;
    must(launch(1,0)==-13);must(refresh());paint(w,0);logmsg("files ready\n");
    for(;;){
        struct gui_event e;next_event(w,&e);if(e.type==GUI_CLOSE)quit(0);
        int c=clicked(&e,&down,0,0,320,200),action=0,err=0;
        if(e.type==GUI_KEY){
            if(e.value=='u')action=1;
            else if(e.value=='n')action=2;
            else if(e.value=='r')action=3;
            else if(e.value>='1'&&e.value<='5')action=4+(int)(e.value-'1');
        }
        if(c){
            if(e.y>=28&&e.y<56)action=e.x<100?1:e.x<200?2:3;
            else if(e.y>=62&&e.y<182)action=4+(int)((e.y-62)/24);
        }
        if(action==1){unsigned n=slen(path);while(n>1&&path[n-1]!='/')n--;path[n>1?n-1:1]=0;err=!refresh();}
        else if(action==2){page=page+5<total?page+5:0;}
        else if(action==3)err=!refresh();
        else if(action>=4)err=!select_entry(page+(unsigned)(action-4));
        if(action)paint(w,(unsigned)err);
    }
}
