#include <assert.h>
#include <stdio.h>
#include "amd_controller.h"
static _Alignas(4096) amd_table first,second;
static struct amd_controller a={.dte=first},b={.dte=second};
int main(void){
    assert(!((uintptr_t)&a.dte[0]&4095)&&!((uintptr_t)&b.dte[0]&4095));
    assert(!((uintptr_t)&a.cmd[0]&4095)&&!((uintptr_t)&a.evt[0]&4095));
    a.dte[0][0]=1;a.cmd[255][1]=2;a.evt[255][0]=3;a.completion=4;
    a.cookie=5;a.tail=16;a.head=32;a.bad=1;a.unit=2;
    assert(!b.dte[0][0]&&!b.cmd[255][1]&&!b.evt[255][0]&&!b.completion);
    assert(!b.cookie&&!b.tail&&!b.head&&!b.bad&&!b.unit);
    b.unit=4;b.cookie=9;assert(a.unit==2&&a.cookie==5);
    for(unsigned i=0;i<65536;i++)
        for(unsigned j=0;j<4;j++)a.dte[i][j]=UINT64_MAX;
    amd_init_table(&a);
    for(unsigned i=0;i<65536;i++){
        assert(a.dte[i][0]==1);
        for(unsigned j=1;j<4;j++)assert(!a.dte[i][j]);
        assert(!b.dte[i][0]);
    }
    assert(a.cmd[255][1]==2 && a.evt[255][0]==3 && a.completion==4);
    puts("Independent controller storage, alignment and state ownership PASS");
}
