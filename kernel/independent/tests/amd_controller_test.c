#include <assert.h>
#include <stdio.h>
#include "amd_controller.h"
static struct amd_controller a,b;
int main(void){
    assert(!((uintptr_t)&a.dte[0]&4095)&&!((uintptr_t)&b.dte[0]&4095));
    assert(!((uintptr_t)&a.cmd[0]&4095)&&!((uintptr_t)&a.evt[0]&4095));
    a.dte[0][0]=1;a.cmd[255][1]=2;a.evt[255][0]=3;a.completion=4;
    a.cookie=5;a.tail=16;a.head=32;a.bad=1;a.unit=2;
    assert(!b.dte[0][0]&&!b.cmd[255][1]&&!b.evt[255][0]&&!b.completion);
    assert(!b.cookie&&!b.tail&&!b.head&&!b.bad&&!b.unit);
    b.unit=4;b.cookie=9;assert(a.unit==2&&a.cookie==5);
    puts("Independent controller storage, alignment and state ownership PASS");
}
