#include "timer.h"
#include "hal.h"
#define MASTER 0x20
#define SLAVE 0xa0
#define PIT_HZ 1193182u
#define TICK_HZ 100u

volatile uint64_t timer_ticks;
volatile unsigned timer_idle_active;
volatile uint64_t timer_idle_events;
static void pic_write(uint16_t port,uint8_t value) {
    hal_out8(port,value);
    hal_wait();
}
static void pic_init(void) {
    pic_write(MASTER+1,0xff);pic_write(SLAVE+1,0xff);
    pic_write(MASTER,0x11);pic_write(SLAVE,0x11);
    pic_write(MASTER+1,0x20);pic_write(SLAVE+1,0x28);
    pic_write(MASTER+1,4);pic_write(SLAVE+1,2);
    pic_write(MASTER+1,1);pic_write(SLAVE+1,1);
    pic_write(MASTER+1,0xff);pic_write(SLAVE+1,0xff);
}
static int masks(uint8_t master) {
    return hal_in8(MASTER+1)==master&&hal_in8(SLAVE+1)==0xff;
}
static void pit_init(void) {
    const uint16_t divisor=(PIT_HZ+TICK_HZ/2)/TICK_HZ;
    hal_out8(0x43,0x34); /* Channel 0, low/high, mode 2, binary. */
    hal_out8(0x40,(uint8_t)divisor);hal_out8(0x40,(uint8_t)(divisor>>8));
}
static void wait_ticks(uint64_t count) {
    uint64_t start=timer_ticks;
    while(timer_ticks-start<count)
        __asm__ volatile("sti; hlt; cli":::"memory");
}
/* Independent PIT channel 2 one-shot. With IRQ0 masked, allow interrupts
 * for about 40ms and verify the counter remains unchanged. Bounded poll;
 * speaker output disabled, original port 0x61 control bits restored. */
static int masked_window(void) {
    uint8_t original=hal_in8(0x61);
    uint8_t quiet=original&~3u;
    uint16_t divisor=(uint16_t)(PIT_HZ/25);
    hal_out8(0x61,quiet);
    hal_out8(0x43,0xb0); /* Channel 2, mode 0. */
    hal_out8(0x42,(uint8_t)divisor);hal_out8(0x42,(uint8_t)(divisor>>8));
    if(hal_in8(0x61)&0x20){hal_out8(0x61,original);return 0;}
    hal_out8(0x61,quiet|1);
    unsigned bound=2000000;
    uint64_t start=timer_ticks;
    __asm__ volatile("sti":::"memory");
    while(!(hal_in8(0x61)&0x20)&&--bound){}
    __asm__ volatile("cli":::"memory");
    hal_out8(0x61,original);
    return bound&&timer_ticks==start;
}
int timer_test(void) {
    __asm__ volatile("cli":::"memory");
    pic_init();
    if(!masks(0xff))return 0;
    timer_ticks=0;
    pit_init();
    pic_write(MASTER+1,0xfe);
    if(!masks(0xfe))return 0;
    wait_ticks(8);
    pic_write(MASTER+1,0xff);
    if(!masks(0xff)||!masked_window())return 0;
    uint64_t stopped=timer_ticks;
    pic_write(MASTER+1,0xfe);
    wait_ticks(8);
    pic_write(MASTER+1,0xff);
    /* Read in-service register: IRQ0 must have been acknowledged. */
    hal_out8(MASTER,0x0b);
    uint8_t in_service=hal_in8(MASTER);
    hal_out8(MASTER,0x0a);
    return masks(0xff)&&!(in_service&1)&&timer_ticks>=stopped+8;
}

/* Caller holds IF clear throughout the scheduler state transition. */
int timer_schedule_enable(void) {
    uint8_t mask=hal_in8(MASTER+1)&~1u;
    pic_write(MASTER+1,mask);
    return hal_in8(MASTER+1)==mask;
}
int timer_schedule_disable(void) {
    uint8_t mask=hal_in8(MASTER+1)|1u;
    pic_write(MASTER+1,mask);
    hal_out8(MASTER,0x0b);
    uint8_t in_service=hal_in8(MASTER);
    hal_out8(MASTER,0x0a);
    return hal_in8(MASTER+1)==mask&&!(in_service&1);
}

int pic_keyboard_enable(void){
    uint8_t mask=hal_in8(MASTER+1)&~2u;
    pic_write(MASTER+1,mask);
    return masks(mask);
}

int pic_mouse_enable(void){
    uint8_t master=hal_in8(MASTER+1)&~4u,slave=hal_in8(SLAVE+1)&~16u;
    pic_write(SLAVE+1,slave);pic_write(MASTER+1,master);
    return hal_in8(MASTER+1)==master&&hal_in8(SLAVE+1)==slave;
}

/* Idle shell only: polling UART/USB/network still needs bounded wakeups.
 * Arm PIT channel 0 for ~1ms once, wait for its IRQ with IF enabled,
 * mask IRQ0 and restore the periodic scheduler configuration.
 * Idle-only IRQs never change timer_ticks or trigger a context switch. */
void timer_idle_poll(void){
    uint8_t mask=hal_in8(MASTER+1);
    if(!(mask&1)){hal_irq_window();return;}
    timer_idle_active=1;
    uint64_t before=timer_idle_events;
    const unsigned divisor=(PIT_HZ+500)/1000;
    hal_out8(0x43,0x30);
    hal_out8(0x40,(uint8_t)divisor);hal_out8(0x40,(uint8_t)(divisor>>8));
    pic_write(MASTER+1,mask&~1u);
    while(timer_idle_events==before)__asm__ volatile("sti; hlt; cli":::"memory");
    pic_write(MASTER+1,mask);
    pit_init();timer_idle_active=0;
}
