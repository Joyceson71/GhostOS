/* Freestanding GhostOS experimental kernel. No Linux or libc dependency. */
#include <stdint.h>
#include <stddef.h>

static void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" :: "a"(value),"Nd"(port));
}
static uint8_t in8(uint16_t port) {
    uint8_t value;
    __asm__ volatile("inb %1,%0" : "=a"(value) : "Nd"(port));
    return value;
}
static void serial_init(void) {
    out8(0x3f9,0); out8(0x3fb,0x80);
    out8(0x3f8,1); out8(0x3f9,0);
    out8(0x3fb,3); out8(0x3fa,0xc7); out8(0x3fc,3);
}
static void serial(const char *s) {
    while(*s) {
        unsigned timeout=1000000;
        while(!(in8(0x3fd)&0x20)&&--timeout) {}
        if(!timeout)return;
        out8(0x3f8,(uint8_t)*s++);
    }
}
static _Noreturn void stop(unsigned code) {
#ifdef GHOST_TEST_EXIT
    __asm__ volatile("outl %0,%1" :: "a"(code),"Nd"((uint16_t)0xf4));
#else
    (void)code;
#endif
    for(;;)__asm__ volatile("cli; hlt");
}
static int boot_info_valid(uint32_t address) {
    /* Never inspect beyond the identity mapping or an unbounded tag list. */
    if(address<4096 || (address&7) || address>0x40000000u-16)return 0;
    const volatile uint32_t *words=(const volatile uint32_t *)(uintptr_t)address;
    uint32_t total=words[0];
    if(total<16 || (total&7) || total>1024*1024 ||
       total>0x40000000u-address || words[1])return 0;
    uint32_t offset=8;
    while(offset<=total-8) {
        const volatile uint32_t *tag=(const volatile uint32_t *)(uintptr_t)(address+offset);
        uint32_t type=tag[0], size=tag[1];
        if(size<8 || size>total-offset)return 0;
        if(type==0)return size==8&&offset+8==total;
        offset+=(size+7)&~7u;
    }
    return 0;
}
_Noreturn void kernel_main(uint32_t magic,uint32_t info) {
    serial_init();
    serial("GhostOS independent kernel 0.0.1\r\n");
    if(magic!=0x36d76289 || !boot_info_valid(info)) {
        serial("GHOST_NATIVE_BOOT_INVALID\r\n");
        stop(0x11);
    }
    uint64_t cr0,cr4;
    uint32_t low,high;
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("mov %%cr4,%0":"=r"(cr4));
    __asm__ volatile("rdmsr":"=a"(low),"=d"(high):"c"(0xc0000080u));
    if(!(cr0&(1ULL<<31)) || !(cr4&(1ULL<<5)) || !(low&(1U<<10))) {
        serial("GHOST_NATIVE_MODE_INVALID\r\n");
        stop(0x11);
    }
    serial("GHOST_NATIVE_LONG_MODE_OK\r\n");
    serial("GHOST_NATIVE_MULTIBOOT2_OK\r\n");
    serial("GHOST_NATIVE_BOOT_OK version=0.0.1 arch=x86_64\r\n");
    stop(0x10);
}
