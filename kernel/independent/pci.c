#include "pci.h"
#include "iommu.h"
#include "acpi.h"
#include "hal.h"
#include "console.h"
#include "spin_guard.h"
#define DEVICES 128
#define DRIVERS 8
struct record {struct pci_device address;uint32_t id;uint16_t class_code;unsigned bound;};
static struct record devices[DEVICES];
static const struct pci_driver *drivers[DRIVERS];
static unsigned count,driver_count,bound_count,scanned,overflow;
static void address(struct pci_device d,unsigned off){
    hal_out32(0xcf8,0x80000000u|((uint32_t)d.bus<<16)|((uint32_t)d.slot<<11)|((uint32_t)d.fn<<8)|(off&0xfc));
}
/* The legacy address/data ports form a single shared transaction.
 * Disable local IRQs before acquiring the cross-CPU lock; these operations
 * are not permitted from NMI handlers. Enumeration/binding still requires
 * external serialization, and DMA remains BSP-only. */
static struct spin_guard config_guard;
static uintptr_t config_enter(void){
    uintptr_t flags;
    __asm__ volatile("pushfq; pop %0; cli":"=r"(flags)::"memory");
    spin_guard_lock(&config_guard);
    return flags;
}
static void config_leave(uintptr_t flags){
    spin_guard_unlock(&config_guard);
    if(flags&(1u<<9))__asm__ volatile("sti":::"memory");
}
uint32_t pci_read(struct pci_device d,unsigned off){
    uintptr_t flags=config_enter();address(d,off);
    uint32_t value=hal_in32(0xcfc);config_leave(flags);return value;
}
void pci_command(struct pci_device d,uint16_t value){
    uintptr_t flags=config_enter();address(d,4);hal_out16(0xcfc,value);config_leave(flags);
}
void pci_write(struct pci_device d,unsigned off,uint32_t value){
    uintptr_t flags=config_enter();address(d,off);hal_out32(0xcfc,value);config_leave(flags);
}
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

/* Read PCI configuration only. No BAR sizing, command register changes
 * or IOMMU MMIO mapping. Match the firmware capability through the
 * actual conventional PCI capability chain (bounded, cycle checked). */
static int ivrs_capability_matches(unsigned unit,unsigned cap,uint64_t base){
    struct pci_device d={(uint8_t)(unit>>8),(uint8_t)((unit>>3)&31),(uint8_t)(unit&7)};
    if((pci_read(d,0)&65535)!=0x1022||(pci_read(d,8)>>16)!=0x0806||
       !(pci_read(d,4)&(1u<<20)))return 0;
    unsigned type=(pci_read(d,12)>>16)&127;
    if(type>1)return 0;
    unsigned next=pci_read(d,0x34)&255;
    uint64_t visited=0;
    for(unsigned i=0;i<48&&next;i++){
        if(next<0x40||next>0xfc||(next&3)||(visited&(1ULL<<(next/4))))return 0;
        visited|=1ULL<<(next/4);
        uint32_t c=pci_read(d,next);
        if(next==cap){
            if(next>0xf4||(c&255)!=0xf||((c>>16)&7)!=3)return 0;
            uint64_t address=((uint64_t)pci_read(d,next+8)<<32)|(pci_read(d,next+4)&~0x3fffULL);
            return address==base;
        }
        next=(c>>8)&255;
    }
    return 0;
}
void pci_ivrs_diagnostics(void){
    if(!pci_scan())return;
    serial("Read-only PCI DMA route diagnostics\r\n");
    for(unsigned i=0;i<count;i++){
        const struct record *r=&devices[i];
        if(r->class_code!=0x0108&&r->class_code!=0x0c03)continue;
        unsigned sid=((unsigned)r->address.bus<<8)|(r->address.slot<<3)|r->address.fn;
        serial("PCI requester ");console_number(sid);serial(": ");
        acpi_ivrs_route_status(sid);
        unsigned unit,cap,requester;
        uint64_t base=acpi_ivrs_route_info(sid,&unit,&requester,&cap);
        if(base)serial(ivrs_capability_matches(unit,cap,base)?
           "IVRS/PCI capability identity: MATCH\r\n":"IVRS/PCI capability identity: UNVERIFIED\r\n");
    }
    serial("Physical DMA activation remains disabled\r\n");
}
