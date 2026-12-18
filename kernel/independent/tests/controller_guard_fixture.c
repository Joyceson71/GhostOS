#include "amd_controller.h"
static struct amd_controller units[2];

/* Exercise real controller fields without privileged IRQ or MMIO access. */
void submit_fixture(unsigned index){
    struct amd_controller *ctl=&units[index];
    spin_guard_lock(&ctl->command_guard);
    ctl->cmd[ctl->tail/16][0]=++ctl->cookie;
    ctl->tail=(ctl->tail+16)&4095;
    spin_guard_unlock(&ctl->command_guard);
}
int verify_fixture(unsigned index,unsigned count){
    struct amd_controller *ctl=&units[index];
    if(count<256||ctl->cookie!=count||ctl->tail!=(count*16%4096))return 0;
    for(unsigned i=count-256;i<count;i++)
        if(ctl->cmd[i%256][0]!=i+1)return 0;
    return 1;
}
