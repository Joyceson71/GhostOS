#include "pci.h"
#include "iommu.h"
#include "hal.h"
#include "console.h"
#define DEVICES 128
#define DRIVERS 8
struct record {struct pci_device address;uint32_t id;uint16_t class_code;unsigned bound;};
static struct record devices[DEVICES];
static const struct pci_driver *drivers[DRIVERS];
static unsigned count,driver_count,bound_count,scanned,overflow;
static void address(struct pci_device d,unsigned off){
    hal_out32(0xcf8,0x80000000u|((uint32_t)d.bus<<16)|((uint32_t)d.slot<<11)|((uint32_t)d.fn<<8)|(off&0xfc));
}
uint32_t pci_read(struct pci_device d,unsigned off){address(d,off);return hal_in32(0xcfc);}
void pci_command(struct pci_device d,uint16_t value){address(d,4);hal_out16(0xcfc,value);}
void pci_write(struct pci_device d,unsigned off,uint32_t value){address(d,off);hal_out32(0xcfc,value);}
int pci_scan(void){
    if(scanned)return !overflow;
    scanned=1;
    for(unsigned b=0;b<256;b++)for(unsigned s=0;s<32;s++){
        struct pci_device d={(uint8_t)b,(uint8_t)s,0};
        uint32_t id=pci_read(d,0);
        if((id&0xffff)==0xffff)continue;
        unsigned functions=(pci_read(d,12)&0x800000)?8:1;
        for(unsigned f=0;f<functions;f++){
            d.fn=(uint8_t)f;id=pci_read(d,0);
            if((id&0xffff)==0xffff)continue;
            if(count==DEVICES){overflow=1;return 0;}
            devices[count++]=(struct record){d,id,(uint16_t)(pci_read(d,8)>>16),0};
        }
    }
    return 1;
}
int pci_bus_zero_only(void){
    if(!pci_scan())return 0;
    for(unsigned i=0;i<count;i++)if(devices[i].address.bus||devices[i].class_code==0x0604)return 0;
    return 1;
}
unsigned pci_count(void){return count;}
unsigned pci_bound_count(void){return bound_count;}
int pci_has_vga(void){
    if(!pci_scan())return 0;
    for(unsigned i=0;i<count;i++)if(devices[i].class_code==0x0300)return 1;
    return 0;
}
/* Drivers are VM-qualified only. No physical PCI DMA activation until a
 * native isolation backend and controller qualification exist. After VT-d
 * ownership begins, only the explicitly isolated AMD paths may bind. */
static int bind(const struct pci_driver *driver,unsigned isolated){
    if(!pci_is_kvm()||!iommu_can_bind(isolated)||!driver||!driver->probe||!pci_scan()||driver_count==DRIVERS)return -1;
    for(unsigned i=0;i<driver_count;i++)
        if(drivers[i]->vendor==driver->vendor&&drivers[i]->device==driver->device)return -1;
    drivers[driver_count++]=driver;
    uint32_t id=((uint32_t)driver->device<<16)|driver->vendor;
    unsigned match=DEVICES;
    for(unsigned i=0;i<count;i++)if(devices[i].id==id){
        if(match!=DEVICES||devices[i].bound)return -1;
        match=i;
    }
    if(match==DEVICES)return 0;
    if(driver->probe(devices[match].address)!=1)return -1;
    devices[match].bound=1;bound_count++;return 1;
}

int pci_bind(const struct pci_driver *d){return bind(d,0);}
int pci_bind_isolated(const struct pci_driver *d){return bind(d,1);}
int pci_is_kvm(void){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(!(c&(1u<<31)))return 0;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x40000000u),"c"(0));
    return b==0x4b4d564b&&c==0x564b4d56&&d==0x4d;
}
static void hexn(unsigned v,unsigned digits){
    static const char h[]="0123456789abcdef";
    while(digits--){char s[2]={h[(v>>(digits*4))&15],0};serial(s);}
}
void pci_inventory(void){
    if(!pci_scan()){serial("PCI inventory incomplete\r\n");return;}
    serial("PCI inventory (configuration reads only)\r\n");
    for(unsigned i=0;i<count;i++){
        const struct record *r=&devices[i];
        unsigned cls=pci_read(r->address,8)>>8;
        hexn(r->address.bus,2);serial(":");hexn(r->address.slot,2);serial(".");hexn(r->address.fn,1);
        serial(" ");hexn(r->id&65535,4);serial(":");hexn(r->id>>16,4);
        serial(" class ");hexn(cls,6);
        serial(r->bound?" bound\r\n":" unbound\r\n");
    }
    serial("PCI inventory complete\r\n");
}
