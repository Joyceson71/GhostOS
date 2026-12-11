#include "console.h"
static void out8(uint16_t port,uint8_t value){
    __asm__ volatile("outb %0,%1"::"a"(value),"Nd"(port));
}
static uint8_t in8(uint16_t port){
    uint8_t value;__asm__ volatile("inb %1,%0":"=a"(value):"Nd"(port));return value;
}
void serial_init(void){
    out8(0x3f9,0);out8(0x3fb,0x80);
    out8(0x3f8,1);out8(0x3f9,0);
    out8(0x3fb,3);out8(0x3fa,0xc7);out8(0x3fc,3);
}
void console_byte(uint8_t c){
    unsigned timeout=1000000;
    while(!(in8(0x3fd)&0x20)&&--timeout){}
    if(timeout)out8(0x3f8,c);
}
void serial(const char *s){while(*s)console_byte((uint8_t)*s++);}
uint8_t console_get(void){
    for(;;){
        uint8_t status=in8(0x3fd);
        if(status&1){uint8_t c=in8(0x3f8);if(!(status&0x1e))return c;}
        __asm__ volatile("pause");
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
