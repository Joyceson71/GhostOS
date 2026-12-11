#include "pci.h"
static void address(struct pci_device d,unsigned off){
    uint32_t a=0x80000000u|((uint32_t)d.bus<<16)|((uint32_t)d.slot<<11)|((uint32_t)d.fn<<8)|(off&0xfc);
    __asm__ volatile("outl %0,%1"::"a"(a),"Nd"((uint16_t)0xcf8):"memory");
}
uint32_t pci_read(struct pci_device d,unsigned off){
    address(d,off);uint32_t value;
    __asm__ volatile("inl %1,%0":"=a"(value):"Nd"((uint16_t)0xcfc):"memory");return value;
}
void pci_command(struct pci_device d,uint16_t value){
    address(d,4);__asm__ volatile("outw %0,%1"::"a"(value),"Nd"((uint16_t)0xcfc):"memory");
}
int pci_find_virtio_block(struct pci_device *out,unsigned *count){
    unsigned matches=0;*count=0;
    /* Scan configured bus numbers using PCI mechanism 1. */
    for(unsigned b=0;b<256;b++)for(unsigned s=0;s<32;s++){
        struct pci_device d={(uint8_t)b,(uint8_t)s,0};
        uint32_t id=pci_read(d,0);
        if((id&0xffff)==0xffff)continue;
        unsigned functions=(pci_read(d,12)&0x800000)?8:1;
        for(unsigned f=0;f<functions;f++){
            d.fn=(uint8_t)f;id=pci_read(d,0);
            if((id&0xffff)==0xffff)continue;
            (*count)++;
            if(id==0x10011af4u){*out=d;matches++;}
        }
    }
    return matches==1?1:matches?-1:0;
}
