#include "acpi.h"
#include "smp.h"
#include "paging.h"
#include "console.h"
#include "hal.h"
#include "aml_static.h"
#include "dmar.h"
#include "ivrs.h"
#include "ivrs_topology.h"
#define MAX_TABLE 262144u
#define CPU_MAX 64u
struct cpu {uint32_t id,uid,flags;};
struct topology {
    struct cpu cpus[CPU_MAX];
    unsigned count,enabled,io_count,overrides,legacy;
    uint64_t lapic;
    uint32_t io_addr,gsi,io_id;
};
static struct topology topo;
static const uint8_t *mmap;
static unsigned found,revision,tables,sleep_ok,reset_ok;
static unsigned fadt_valid,c2_latency,c3_latency,acpi_profile,fadt_flags,ssdt_count,ecdt_count,ivrs_count,dmar_count;
static struct aml_summary aml_power;
static int aml_result;
static uint64_t dmar_base;
static const uint8_t *dmar_table;
static unsigned dmar_length,ivrs_length;
static const uint8_t *ivrs_table;
uint64_t acpi_ivrs_device(unsigned sid,unsigned *id,unsigned *cap){
    struct ivrs_unit u;
    if(!found||ivrs_count!=1||!ivrs_single(ivrs_table,ivrs_length,sid,&u))return 0;
    if(id)*id=u.sid;
    if(cap)*cap=u.cap;
    return u.base;
}
/* The lab requires strict route agreement in addition to the narrow
 * activation filter above. A diagnostic route alone cannot enable DMA. */
static int acpi_ivrs_resolve(unsigned sid,struct ivrs_route *out){
    struct ivrs_topology top;
    return found&&ivrs_count==1&&sid<=65535&&
           ivrs_topology_read(ivrs_table,ivrs_length,&top)&&
           ivrs_strict_resolve(ivrs_table,ivrs_length,&top,0,sid,out);
}
uint64_t acpi_ivrs_route_info(unsigned sid,unsigned *unit,unsigned *requester,unsigned *cap){
    struct ivrs_route r;
    if(!acpi_ivrs_resolve(sid,&r))return 0;
    if(unit)*unit=r.unit;
    if(requester)*requester=r.requester;
    if(cap)*cap=r.cap;
    return r.base;
}
void acpi_ivrs_route_status(unsigned sid){
    struct ivrs_route r;
    if(!acpi_ivrs_resolve(sid,&r)){
        serial("IVRS route unavailable or ambiguous\r\n");return;
    }
    serial("IVRS diagnostic unit/requester: ");console_number(r.unit);serial("/");
    console_number(r.requester);serial("\r\nIVRS routing diagnostic only; activation policy unchanged\r\n");
}
uint64_t acpi_dmar_base(void){return found&&dmar_count==1?dmar_base:0;}
uint64_t acpi_dmar_device(unsigned sid){return found&&dmar_count==1&&dmar_base?dmar_single(dmar_table,dmar_length,sid):0;}
static uint16_t pm1a,pm1b,smi,reset_port;
static uint8_t enable_value,reset_value,s5a,s5b;
static uintptr_t lapic,ioapic;
static unsigned apic_id,apic_version,io_version,io_pins,apic_ok;
static volatile uint64_t apic_irqs;
static uint32_t u32(const uint8_t *p){return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint64_t u64(const uint8_t *p){return u32(p)|((uint64_t)u32(p+4)<<32);}
static int eq(const uint8_t *p,const char *s,unsigned n){for(unsigned i=0;i<n;i++)if(p[i]!=(uint8_t)s[i])return 0;return 1;}
static int checksum(const uint8_t *p,unsigned n){unsigned s=0;for(unsigned i=0;i<n;i++)s+=p[i];return !(s&255);}
static int reserved(uint64_t addr,unsigned n){
    if(!mmap||addr<4096||addr>=0x40000000ULL||!n||n>0x40000000ULL-addr)return 0;
    unsigned size=u32(mmap+4),stride=u32(mmap+8);
    for(unsigned i=16;i<size;i+=stride){
        const uint8_t *p=mmap+i;uint64_t base=u64(p),len=u64(p+8);
        unsigned type=u32(p+16);
        if((type==2||type==3||type==4)&&addr>=base&&addr-base<len&&n<=len-(addr-base))return 1;
    }
    return 0;
}
static const uint8_t *table(uint64_t addr,const char *signature){
    if(!reserved(addr,36))return 0;
    const uint8_t *p=(const uint8_t *)(uintptr_t)addr;
    unsigned n=u32(p+4);
    if(n<36||n>MAX_TABLE||!reserved(addr,n)||(signature&&!eq(p,signature,4))||!checksum(p,n))return 0;
    return p;
}
static int add_cpu(struct topology *t,uint32_t id,uint32_t uid,uint32_t flags){
    if(t->count==CPU_MAX)return 0;
    for(unsigned i=0;i<t->count;i++)if(t->cpus[i].id==id||t->cpus[i].uid==uid)return 0;
    t->cpus[t->count++]=(struct cpu){id,uid,flags};
    if(flags&1)t->enabled++;
    return 1;
}
static int madt(const uint8_t *p,unsigned n,struct topology *t){
    if(n<44)return 0;
    *t=(struct topology){.lapic=u32(p+36),.legacy=u32(p+40)&1};
    unsigned override=0;
    for(unsigned i=44;i<n;){
        if(n-i<2||p[i+1]<2||p[i+1]>n-i)return 0;
        unsigned len=p[i+1],type=p[i];
        const uint8_t *a=p+i;
        if(type==0){if(len!=8||!add_cpu(t,a[3],a[2],u32(a+4)))return 0;}
        else if(type==9){if(len!=16||!add_cpu(t,u32(a+4),u32(a+12),u32(a+8)))return 0;}
        else if(type==1){
            if(len!=12||!u32(a+4)||(u32(a+4)&4095))return 0;
            if(!t->io_count){t->io_id=a[2];t->io_addr=u32(a+4);t->gsi=u32(a+8);}
            t->io_count++;
        }else if(type==2){if(len!=10||a[2]||a[3]>=16)return 0;t->overrides++;}
        else if(type==5){if(len!=12||override++)return 0;t->lapic=u64(a+4);}
        i+=len;
    }
    return t->enabled&&t->lapic&&!(t->lapic&4095);
}
static int integer(const uint8_t *p,unsigned end,unsigned *i,unsigned *v){
    if(*i>=end)return 0;
    unsigned c=p[(*i)++];
    if(c<=1){*v=c;return 1;}
    unsigned bytes=c==0x0a?1:c==0x0b?2:c==0x0c?4:0;
    if(!bytes||bytes>end-*i)return 0;
    *v=0;for(unsigned j=0;j<bytes;j++)*v|=(unsigned)p[(*i)++]<<(8*j);
    return 1;
}
/* Restricted static Name(_S5_, Package(...)) decoder, not an AML interpreter.
 * Only lab power commands use the result; ambiguous matches are rejected. */
static int sleep_types(const uint8_t *p,unsigned n,uint8_t *a,uint8_t *b){
    unsigned matches=0;
    for(unsigned i=0;i+8<n;i++){
        if(p[i]!=8)continue;
        unsigned j=i+1;if(p[j]==0x5c)j++;
        if(j+6>=n||!eq(p+j,"_S5_",4)||p[j+4]!=0x12)continue;
        j+=5;unsigned start=j,lead=p[j++],follow=lead>>6;
        if(follow>n-j||(follow&&(lead&0x30)))return 0;
        unsigned len=follow?lead&15:lead&63;
        for(unsigned k=0;k<follow;k++)len|=(unsigned)p[j++]<<(4+8*k);
        if(len>n-start||len<j-start+3)return 0;
        unsigned end=start+len,items=p[j++],x,y;
        if(items<2||!integer(p,end,&j,&x)||!integer(p,end,&j,&y)||x>7||y>7||matches++)return 0;
        *a=(uint8_t)x;*b=(uint8_t)y;
    }
    return matches==1;
}
static void fadt(const uint8_t *p){
    unsigned n=u32(p+4);
    if(n<116)return;
    fadt_valid=1;acpi_profile=p[45];fadt_flags=u32(p+112);
    c2_latency=p[96]|((unsigned)p[97]<<8);
    c3_latency=p[98]|((unsigned)p[99]<<8);
    uint32_t a=u32(p+64),b=u32(p+68),s=u32(p+48);
    if(n>=129&&(u32(p+112)&(1u<<10))&&p[116]==1&&p[117]==8&&p[118]==0&&
       (p[119]==0||p[119]==1)&&u64(p+120)>0&&u64(p+120)<=65535){
        reset_port=(uint16_t)u64(p+120);reset_value=p[128];reset_ok=1;
    }
    uint64_t addr=n>=148&&u64(p+140)?u64(p+140):u32(p+40);
    const uint8_t *dsdt=table(addr,"DSDT");
    if(dsdt)aml_result=aml_static_scan(dsdt+36,u32(dsdt+4)-36,&aml_power)?1:-1;
    if((u32(p+112)&(1u<<20))||p[89]!=2||!a||a>65534||b>65534||s>65535)return;
    if(!dsdt||!sleep_types(dsdt+36,u32(dsdt+4)-36,&s5a,&s5b))return;
    pm1a=(uint16_t)a;pm1b=(uint16_t)b;smi=(uint16_t)s;enable_value=p[52];sleep_ok=1;
}
static int kvm(void){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(!(c&(1u<<31)))return 0;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x40000000),"c"(0));
    return b==0x4b4d564b&&c==0x564b4d56&&d==0x4d;
}
static uint32_t ar(unsigned off){return *(volatile uint32_t *)(lapic+off);}
static void aw(unsigned off,uint32_t v){*(volatile uint32_t *)(lapic+off)=v;}
static void apic_discover(void){
    if(!kvm())return;
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(!(d&(1u<<9)))return;
    __asm__ volatile("rdmsr":"=a"(a),"=d"(d):"c"(0x1b));
    uint64_t base=((uint64_t)d<<32)|a;
    if(!(base&(1u<<11))||(base&(1u<<10))||(base&0x000ffffffffff000ULL)!=topo.lapic)return;
    lapic=paging_apic_mmio(0,topo.lapic);
    if(!lapic)return;
    apic_id=ar(0x20)>>24;apic_version=ar(0x30)&255;
    unsigned match=0;
    for(unsigned i=0;i<topo.count;i++)if((topo.cpus[i].flags&1)&&topo.cpus[i].id==apic_id)match=1;
    if(!match||!apic_version||apic_version==255){lapic=0;return;}
    if(topo.io_count==1&&topo.io_addr!=topo.lapic){
        ioapic=paging_apic_mmio(1,topo.io_addr);
        if(ioapic){
            *(volatile uint32_t *)ioapic=0;
            uint32_t id=*(volatile uint32_t *)(ioapic+0x10)>>24;
            *(volatile uint32_t *)ioapic=1;
            uint32_t v=*(volatile uint32_t *)(ioapic+0x10);
            io_version=v&255;io_pins=((v>>16)&255)+1;
            if(id!=topo.io_id||!io_version||io_version==255||io_pins>120){ioapic=0;io_pins=0;}
        }
    }
}
int acpi_init(uint32_t info){
    const uint8_t *p=(const uint8_t *)(uintptr_t)info,*old=0,*new=0;
    unsigned total=u32(p),oldn=0,newn=0;
    for(unsigned i=8;i<total-8;i+=(u32(p+i+4)+7)&~7u){
        unsigned type=u32(p+i),n=u32(p+i+4);
        if(type==6)mmap=p+i;
        if(type==14){if(old)return 0;old=p+i+8;oldn=n-8;}
        if(type==15){if(new)return 0;new=p+i+8;newn=n-8;}
    }
    const uint8_t *r=new?new:old;unsigned n=new?newn:oldn;
    if(!r||n<20||!eq(r,"RSD PTR ",8)||!checksum(r,20))return 0;
    revision=r[15];
    if(new&&(n<36||revision<2||u32(r+20)<36||u32(r+20)>n||!checksum(r,u32(r+20))))return 0;
    uint64_t root=new?u64(r+24):0;
    unsigned width=root?8:4;
    if(!root)root=u32(r+16);
    const uint8_t *s=table(root,width==8?"XSDT":"RSDT");
    if(!s||(u32(s+4)-36)%width||(u32(s+4)-36)/width>128)return 0;
    const uint8_t *m=0,*f=0;
    for(unsigned i=36;i<u32(s+4);i+=width){
        uint64_t addr=width==8?u64(s+i):u32(s+i);
        const uint8_t *t=table(addr,0);
        if(!t)continue;
        tables++;
        ssdt_count+=eq(t,"SSDT",4);ecdt_count+=eq(t,"ECDT",4);
        if(eq(t,"IVRS",4)){ivrs_count++;ivrs_table=t;ivrs_length=u32(t+4);}
        if(eq(t,"DMAR",4)){dmar_count++;dmar_table=t;dmar_length=u32(t+4);dmar_base=dmar_single(t,dmar_length,65536);}
        if(eq(t,"APIC",4)){if(m)return 0;m=t;}
        if(eq(t,"FACP",4)){if(f)return 0;f=t;}
    }
    if(!m||!madt(m,u32(m+4),&topo))return 0;
    if(f)fadt(f);
    found=1;apic_discover();return 1;
}
void apic_interrupt(void){apic_irqs++;if(lapic)aw(0xb0,0);}
int acpi_apic_test(void){
    if(!lapic)return -19;
    /* Do not reroute PIC IRQs or alter LINT configuration. */
    if(ar(0x300)&(1u<<12))return -16;
    uint32_t svr=ar(0xf0),tpr=ar(0x80);
    uint64_t before=apic_irqs;
    aw(0xf0,(svr&~255u)|0x1ff);aw(0x80,0);
    aw(0x300,(1u<<18)|0x50); /* fixed self IPI */
    unsigned bound=2000000;
    while(apic_irqs==before&&--bound)hal_irq_window();
    aw(0x80,tpr);aw(0xf0,svr);
    apic_ok=bound&&apic_irqs==before+1;
    return apic_ok?0:-5;
}
int acpi_timer_test(void){
    if(!lapic)return -19;
    uint32_t old_lvt=ar(0x320),old_div=ar(0x3e0);
    if((ar(0x390)||ar(0x380))&&!(old_lvt&(1u<<16)))return -16;
    uint32_t svr=ar(0xf0),tpr=ar(0x80);
    uint64_t before=apic_irqs;
    aw(0xf0,(svr&~255u)|0x1ff);aw(0x80,0);
    aw(0x320,0x10050);aw(0x3e0,3); /* divide by 16 */
    aw(0x320,0x50);aw(0x380,100000);
    unsigned bound=4000000;
    while(apic_irqs==before&&--bound)hal_irq_window();
    aw(0x320,0x10050);aw(0x380,0);
    aw(0x3e0,old_div);aw(0x320,old_lvt);
    aw(0x80,tpr);aw(0xf0,svr);
    return bound&&apic_irqs==before+1?0:-5;
}
void acpi_status(void){
    serial(found?"ACPI: validated\r\n":"ACPI: unavailable\r\n");
    serial("ACPI revision: ");console_number(revision);
    serial("\r\nValidated tables: ");console_number(tables);
    serial(sleep_ok&&kvm()&&pm1a==0x604&&!pm1b&&(!smi||smi==0xb2)?"\r\nS5 shutdown: available\r\n":"\r\nS5 shutdown: unavailable\r\n");
    serial(reset_ok&&kvm()&&reset_port==0xcf9&&(reset_value==6||reset_value==15)?"ACPI reset: available\r\n":"ACPI reset: unavailable\r\n");
    serial(lapic?"Local APIC: mapped\r\n":"Local APIC: unavailable\r\n");
    serial("Local APIC ID: ");console_number(apic_id);
    serial("\r\nLocal APIC version: ");console_number(apic_version);
    serial("\r\nIOAPIC count: ");console_number(topo.io_count);
    serial("\r\nIOAPIC version: ");console_number(io_version);
    serial("\r\nIOAPIC pins: ");console_number(io_pins);
    serial("\r\nIRQ overrides: ");console_number(topo.overrides);
    serial("\r\nAPIC interrupts: ");console_number(apic_irqs);
    serial(apic_ok?"\r\nAPIC self IPI: passed\r\n":"\r\nAPIC self IPI: not verified\r\n");
    serial("Legacy PIC/PIT routing retained\r\n");
}
void acpi_cpus(void){
    serial("Enabled processors: ");console_number(topo.enabled);
    serial("\r\nDiscovered processor records: ");console_number(topo.count);serial("\r\n");
    for(unsigned i=0;i<topo.count;i++){
        struct cpu *c=&topo.cpus[i];serial("APIC ID ");console_number(c->id);
        serial(" ACPI UID ");console_number(c->uid);
        serial(c->flags&1?" enabled\r\n":" disabled\r\n");
    }
    serial("Running processors: ");console_number(smp_online_count());serial("\r\n");
}
int acpi_power(unsigned reboot){
    if(!found||!kvm())return -19;
    if(reboot){
        if(!reset_ok||reset_port!=0xcf9||(reset_value!=6&&reset_value!=15))return -19;
        serial("ACPI reboot requested\r\n");hal_out8(reset_port,reset_value);
    }else{
        if(!sleep_ok||pm1a!=0x604||pm1b||(smi&&smi!=0xb2))return -19;
        if(!(hal_in16(pm1a)&1)){
            if(!smi||!enable_value)return -19;
            hal_out8(smi,enable_value);
            unsigned i=2000000;while(!(hal_in16(pm1a)&1)&&--i)hal_wait();
            if(!i)return -5;
        }
        serial("ACPI S5 shutdown requested\r\n");
        uint16_t a=(hal_in16(pm1a)&~0x3c00u)|((uint16_t)s5a<<10)|0x2000;
        if(pm1b){uint16_t b=(hal_in16(pm1b)&~0x3c00u)|((uint16_t)s5b<<10)|0x2000;hal_out16(pm1b,b);}
        hal_out16(pm1a,a);
    }
    for(unsigned i=0;i<1000000;i++)hal_wait();
    return -5;
}
int acpi_test(void){
    uint8_t p[60]={0};struct topology t;
    p[38]=0xe0;p[39]=0xfe;p[44]=0;p[45]=8;p[46]=0;p[47]=0;p[48]=1;
    p[52]=0;p[53]=8;p[54]=1;p[55]=1;p[56]=1;
    if(!madt(p,sizeof p,&t)||t.enabled!=2)return 0;
    p[55]=0;if(madt(p,sizeof p,&t))return 0;
    p[55]=1;p[53]=0;if(madt(p,sizeof p,&t))return 0;
    uint8_t aml[]={8,0x5c,'_','S','5','_',0x12,6,2,0x0a,5,0x0a,5};
    uint8_t a,b;
    if(!sleep_types(aml,sizeof aml,&a,&b)||a!=5||b!=5)return 0;
    aml[7]=63;if(sleep_types(aml,sizeof aml,&a,&b))return 0;
    uint8_t x2[60]={0};
    x2[38]=0xe0;x2[39]=0xfe;x2[44]=9;x2[45]=16;
    x2[48]=7;x2[52]=1;x2[56]=9;
    if(!madt(x2,sizeof x2,&t)||t.count!=1||t.cpus[0].id!=7||t.cpus[0].uid!=9)return 0;
    x2[45]=17;if(madt(x2,sizeof x2,&t))return 0;
    const uint8_t c[]={1,255},bad[]={1,254};return checksum(c,2)&&!checksum(bad,2);
}

uintptr_t acpi_local_apic(void){return lapic;}
unsigned acpi_cpu_ids(unsigned *ids,unsigned cap){
    if(!lapic||!found||!kvm())return 0;
    unsigned n=0;
    for(unsigned i=0;i<topo.count;i++)if(topo.cpus[i].flags&1){
        if(n==cap||topo.cpus[i].id>255)return 0;
        ids[n++]=topo.cpus[i].id;
    }
    return n;
}

void acpi_cpu_power_status(void){
    unsigned a,b,c,d,max,extended;
    __asm__ volatile("cpuid":"=a"(max),"=b"(b),"=c"(c),"=d"(d):"a"(0),"c"(0));
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    serial("PCID supported: ");console_number((c>>17)&1u);
    serial("\r\nPCID enabled: ");console_number(paging_pcid_enabled());
    serial("\r\nTSC deadline supported: ");console_number((c>>24)&1u);
    serial("\r\nMONITOR/MWAIT supported: ");console_number((c>>3)&1u);
    if(max>=6){
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(6),"c"(0));
        serial("\r\nARAT supported: ");console_number((a>>2)&1u);
        serial("\r\nCPUID.6 HWP bit: ");console_number((a>>7)&1u);
    }
    __asm__ volatile("cpuid":"=a"(extended),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000000u),"c"(0));
    if(extended>=0x80000007u){
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000007u),"c"(0));
        serial("\r\nInvariant TSC supported: ");console_number((d>>8)&1u);
    }
    if(max>=0x16){
        __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x16),"c"(0));
        if((a&65535)&&(b&65535)){
            serial("\r\nNominal frequency MHz: ");console_number(a&65535);
            serial("\r\nMaximum advertised MHz: ");console_number(b&65535);
        }
    }
    if(fadt_valid){
        serial("\r\nACPI preferred profile: ");console_number(acpi_profile);
        serial("\r\nFADT legacy C2/C3 latency us: ");console_number(c2_latency);
        serial("/");console_number(c3_latency);
    }
    serial("\r\nValidated SSDT/ECDT/IVRS/DMAR counts: ");
    console_number(ssdt_count);serial("/");console_number(ecdt_count);serial("/");console_number(ivrs_count);serial("/");console_number(dmar_count);
    if(ivrs_count==1){
        struct ivrs_inventory info;
        if(ivrs_inventory_scan(ivrs_table,ivrs_length,&info)){
            serial("\r\nIVRS inventory units/descriptors/ranges/aliases/special/IVMD: ");
            console_number(info.units);serial("/");console_number(info.descriptors);serial("/");
            console_number(info.ranges);serial("/");console_number(info.aliases);serial("/");
            console_number(info.special);serial("/");console_number(info.ivmd);
            serial("\r\nIVRS ACPI HID records: ");console_number(info.hids);
        }else serial("\r\nIVRS inventory: unsupported or malformed");
    }
    if(fadt_valid){
        serial("\r\nFADT low-power S0 idle advertised: ");console_number((fadt_flags>>21)&1u);
        serial("\r\nFADT hardware reduced ACPI: ");console_number((fadt_flags>>20)&1u);
    }
    serial("\r\nBattery/thermal methods: not evaluated");
    serial("\r\nAML static subset: ");
    serial(aml_result==1?"parsed":aml_result<0?"unsupported or malformed":"no DSDT");
    if(aml_result==1){
        serial("; _CST/_PSS/_CPC literal package names ");
        console_number(aml_power.cst);serial("/");console_number(aml_power.pss);serial("/");console_number(aml_power.cpc);
    }
    serial("\r\nPower control: read-only discovery; HLT idle only\r\n");
}
