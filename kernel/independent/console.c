#include "console.h"
#include "hal.h"
#include "timer.h"
#include "keyboard.h"
#include "vga.h"
#include "graphics.h"
#include "net.h"
#include "usb.h"
void serial_init(void){
    hal_out8(0x3f9,0);hal_out8(0x3fb,0x80);
    hal_out8(0x3f8,1);hal_out8(0x3f9,0);
    hal_out8(0x3fb,3);hal_out8(0x3fa,0xc7);hal_out8(0x3fc,3);
}
void console_byte(uint8_t c){
    vga_byte(c);
    graphics_console(c);
    unsigned timeout=1000000;
    while(!(hal_in8(0x3fd)&0x20)&&--timeout){}
    if(timeout)hal_out8(0x3f8,c);
}
void serial(const char *s){while(*s)console_byte((uint8_t)*s++);}
int console_try_get(uint8_t *key){
    usb_poll();
    if(keyboard_get(key))return 1;
    uint8_t status=hal_in8(0x3fd);
    if(status&1){uint8_t c=hal_in8(0x3f8);if(!(status&0x1e)){*key=c;return 1;}}
    return 0;
}
uint8_t console_get(void){
    /* Brief spin for a burst of UART characters, then bounded one-shot sleep. */
    for(unsigned spin=0;;){
        uint8_t key;if(console_try_get(&key))return key;
        net_poll();
        if(spin<64){spin++;hal_irq_window();}else timer_idle_poll();
    }
}
void console_text(const uint8_t *s,size_t n){
    for(size_t i=0;i<n;i++){
        uint8_t c=s[i];
        if(c=='\n')serial("\r\n");
        else console_byte(c>=32&&c<=126?c:'.');
    }
}
void console_number(uint64_t n){
    char digits[20];unsigned i=0;
    do{digits[i++]=(char)('0'+n%10);n/=10;}while(n);
    while(i)console_byte((uint8_t)digits[--i]);
}
