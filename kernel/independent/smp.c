#include "smp.h"
#include "mp_sched.h"
#include "acpi.h"
#include "paging.h"
#include "console.h"
#include "hal.h"
#include "memory.h"
#include "user.h"
#define MAX_CPU 8u
#define STACK 16384u
#define JOBS 32u
#define CANARY 0x534d5047484f5354ULL
#define LIMIT 10000000u
typedef struct {unsigned held;} spinlock;
static void lock(spinlock *l){
    while(__atomic_exchange_n(&l->held,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&l->held,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void unlock(spinlock *l){__atomic_store_n(&l->held,0,__ATOMIC_RELEASE);}
static unsigned load(unsigned *p){return __atomic_load_n(p,__ATOMIC_ACQUIRE);}
static void store(unsigned *p,unsigned v){__atomic_store_n(p,v,__ATOMIC_RELEASE);}
struct cpu {unsigned id,online,irqs,jobs,protections;uintptr_t stack_seen;};
static struct cpu cpus[MAX_CPU];
static struct {uint8_t guard[4096];uint64_t usable[STACK/8];} stacks[MAX_CPU-1] __attribute__((aligned(4096)));
int smp_guards(void){
    for(unsigned i=0;i<sizeof stacks/sizeof stacks[0];i++)
        if(!paging_kernel_guard((uintptr_t)stacks[i].guard))return 0;
    return 1;
}
static uintptr_t stack_tops[256];
static unsigned count=1,started,failed,active;
static unsigned fast_cpu_index,aux_ready[MAX_CPU];
static unsigned latency_ack[MAX_CPU];
static uintptr_t lapic;
static struct __attribute__((packed)){uint16_t limit;uint64_t base;} idtr;
static uint32_t boot_info;
static spinlock queue_lock,work_lock;
struct job {unsigned cpu,number,state;};
static struct job jobs[JOBS];
static unsigned job_count,completed,arrived,gate,atomic_total,locked_total;
static unsigned wanted_irqs[MAX_CPU];
static uintptr_t test_frames[MAX_CPU][4];
static struct user_space probe_spaces[MAX_CPU];
static unsigned probe_entered[MAX_CPU];
static unsigned tlb_phase,tlb_ack[MAX_CPU],tlb_runs;
static uint64_t tlb_seen[MAX_CPU];
static unsigned tlb_failed;
#define PROBE 0xc0c00000ULL
static void alloc_probe(unsigned cpu){
    for(unsigned j=0;j<4;j++){
        uintptr_t p=physical_alloc();test_frames[cpu][j]=p;
        if(!p){store(&failed,1);continue;}
        volatile uint64_t *v=(volatile uint64_t *)p;
        if(*v)store(&failed,1);
        *v=0x47480000ULL+cpu*4+j;
    }
    if(cpu){
        struct user_space *space=&probe_spaces[cpu];
        probe_entered[cpu]=0;
        if(!test_frames[cpu][0]||!test_frames[cpu][1]||
           !paging_space_create(space,test_frames[cpu][0],test_frames[cpu][1],0)||
           !paging_space_enter(space))store(&failed,1);
        else probe_entered[cpu]=1;
    }
}
static void free_probe(unsigned cpu){
    if(cpu){
        if(probe_entered[cpu]&&!paging_user_leave(&probe_spaces[cpu])){store(&failed,1);return;}
        if(!paging_space_destroy(&probe_spaces[cpu])){store(&failed,1);return;}
        probe_entered[cpu]=0;
    }
    for(unsigned j=0;j<4;j++){
        uintptr_t p=test_frames[cpu][j];
        if(!p)continue;
        if(*(volatile uint64_t *)p!=0x47480000ULL+cpu*4+j||!physical_free(p))store(&failed,1);
    }
}
static int check_probes(void){
    for(unsigned i=0;i<count*4;i++){
        uintptr_t p=test_frames[i/4][i%4];if(!p)return 0;
        for(unsigned j=0;j<i;j++)if(p==test_frames[j/4][j%4])return 0;
        if(*(volatile uint64_t *)p!=0x47480000ULL+i)return 0;
    }
    for(unsigned i=1;i<count;i++){
        if(!probe_entered[i]||paging_space_destroy(&probe_spaces[i])||
           paging_space_shared(&probe_spaces[i],test_frames[0][0])||
           paging_mp_space(&probe_spaces[i]))return 0;
    }
    return 1;
}

extern const uint8_t ap_blob_start[],ap_blob_end[],ap_blob_cr3[],ap_blob_stacks[],ap_blob_entry[];
static uint32_t ar(unsigned o){return *(volatile uint32_t *)(lapic+o);}
static void aw(unsigned o,uint32_t v){*(volatile uint32_t *)(lapic+o)=v;}
static unsigned current_id(void){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    return b>>24;
}
static unsigned slot(unsigned id){for(unsigned i=0;i<count;i++)if(cpus[i].id==id)return i;return MAX_CPU;}
static int icr_idle(void){
    for(unsigned i=0;i<LIMIT;i++){if(!(ar(0x300)&(1u<<12)))return 1;__asm__ volatile("pause");}return 0;
}
static int send(unsigned id,unsigned cmd){
    if(!icr_idle())return 0;
    aw(0x310,id<<24);aw(0x300,cmd);return icr_idle();
}
/* PIT channel 2 bounded one-shot delay, speaker disabled. */
static int delay(void){
    uint8_t orig=hal_in8(0x61),quiet=orig&~3u;
    hal_out8(0x61,quiet);hal_out8(0x43,0xb0);
    hal_out8(0x42,0x9c);hal_out8(0x42,0x2e); /* 11932 ticks ~10ms */
    hal_out8(0x61,quiet|1);
    unsigned n=LIMIT;while(!(hal_in8(0x61)&0x20)&&--n)__asm__ volatile("pause");
    hal_out8(0x61,orig);return n!=0;
}
static int page_available(void){
    const uint32_t *p=(const uint32_t *)(uintptr_t)boot_info;
    unsigned total=p[0],available=0;
    if(boot_info<0x9000&&boot_info+total>0x8000)return 0;
    const uint8_t *b=(const uint8_t *)p;
    for(unsigned i=8;i<total-8;){
        const uint32_t *t=(const uint32_t *)(b+i);
        if(t[0]==6){
            for(unsigned j=16;j<t[1];j+=t[2]){
                const uint64_t *v=(const uint64_t *)(b+i+j);
                unsigned type=*(const uint32_t *)(b+i+j+16);
                if(v[0]<0x9000&&v[1]&&(v[0]>=0x8000||v[1]>0x8000-v[0])){
                    if(type!=1)return 0;
                    if(v[0]<=0x8000&&v[1]>=0x9000-v[0])available=1;
                }
            }
        }
        i+=(t[1]+7)&~7u;
    }
    return available;
}
void smp_boot_info(uint32_t info){boot_info=info;cpus[0].protections=paging_cpu_features();cpus[0].id=current_id();cpus[0].online=1;}
/* TSC_AUX is privileged to write; ring 3 cannot forge the CPU number.
 * Enable the fast path only after every online CPU has installed it. */
static void cpu_aux_init(unsigned i){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000000u),"c"(0));
    if(a<0x80000001u)return;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x80000001u),"c"(0));
    if(!(d&(1u<<27)))return;
    __asm__ volatile("wrmsr"::"c"(0xc0000103u),"a"(i),"d"(0u):"memory");
    unsigned aux;
    __asm__ volatile("rdtscp":"=a"(a),"=d"(d),"=c"(aux)::"memory");
    if(aux==i)store(&aux_ready[i],1);
}
unsigned smp_cpu_index(void){
    if(load(&fast_cpu_index)){
        unsigned lo,hi,aux;
        __asm__ volatile("rdtscp":"=a"(lo),"=d"(hi),"=c"(aux)::"memory");
        if(aux<count)return aux;
        user_test_fault();
    }
    return slot(current_id());
}
int smp_ready(void){return started&&!load(&failed);}
int smp_wake(unsigned i){return i&&i<count&&load(&cpus[i].online)&&send(cpus[i].id,0x51);}
int smp_sched_wake(unsigned i){return i&&i<count&&load(&cpus[i].online)&&send(cpus[i].id,0x54);}
void smp_sched_interrupt(void){if(lapic)aw(0xb0,0);}
void smp_latency_interrupt(void){
    unsigned i=smp_cpu_index();
    if(lapic)aw(0xb0,0);
    if(i<MAX_CPU)__atomic_fetch_add(&latency_ack[i],1,__ATOMIC_RELEASE);
}
static uint64_t irq_clock(void){
    unsigned lo,hi;
    __asm__ volatile("lfence; rdtsc; lfence":"=a"(lo),"=d"(hi)::"memory");
    return ((uint64_t)hi<<32)|lo;
}
int smp_latency(void){
    if(!smp_ready()||count<2)return -19;
    if(load(&active)||!mp_idle())return -16;
    for(unsigned cpu=1;cpu<count;cpu++){
        uint64_t min=UINT64_MAX,max=0,total=0;
        for(unsigned j=0;j<64;j++){
            unsigned expected=load(&latency_ack[cpu])+1;
            uint64_t start=irq_clock();
            if(!send(cpus[cpu].id,0x55))return -5;
            unsigned bound=LIMIT;
            while(load(&latency_ack[cpu])!=expected&&--bound)__asm__ volatile("pause");
            if(!bound)return -5;
            uint64_t elapsed=irq_clock()-start;
            if(elapsed<min)min=elapsed;
            if(elapsed>max)max=elapsed;
            total+=elapsed;
        }
        serial("CPU ");console_number(cpu);serial(" IPI round-trip TSC min/avg/max ");
        console_number(min);serial("/");console_number(total/64);serial("/");console_number(max);serial("\r\n");
    }
    return 0;
}
unsigned smp_online_count(void){
    unsigned n=1;for(unsigned i=1;i<count;i++)n+=load(&cpus[i].online)!=0;return n;
}
void smp_interrupt(void){
    unsigned i=smp_cpu_index();
    if(i<MAX_CPU)__atomic_fetch_add(&cpus[i].irqs,1,__ATOMIC_RELAXED);
    if(lapic)aw(0xb0,0);
}
/* Pinned first-wave jobs rendezvous, then all CPUs contend on a lock
 * and a separate atomic counter. Later jobs are taken from a shared queue. */
static int execute(unsigned cpu){
    unsigned j=JOBS;
    lock(&queue_lock);
    if(!load(&active)||(cpu&&load(&cpus[cpu].irqs)!=wanted_irqs[cpu])){unlock(&queue_lock);return 0;}
    for(unsigned i=0;i<job_count;i++)if(!jobs[i].state&&(jobs[i].cpu==cpu||jobs[i].cpu==MAX_CPU)){
        jobs[i].state=1;j=i;break;
    }
    unlock(&queue_lock);
    if(j==JOBS)return 0;
    if(jobs[j].number==0){
        alloc_probe(cpu);
        __atomic_fetch_add(&arrived,1,__ATOMIC_ACQ_REL);
        unsigned n=LIMIT;while(!load(&gate)&&--n)__asm__ volatile("pause");
        if(!n){store(&failed,1);store(&gate,1);}
        free_probe(cpu);
    }
    for(unsigned i=0;i<1024;i++){
        __atomic_fetch_add(&atomic_total,1,__ATOMIC_RELAXED);
        lock(&work_lock);locked_total++;unlock(&work_lock);
    }
    __atomic_fetch_add(&cpus[cpu].jobs,1,__ATOMIC_RELAXED);
    lock(&queue_lock);jobs[j].state=2;unlock(&queue_lock);
    __atomic_fetch_add(&completed,1,__ATOMIC_RELEASE);
    return 1;
}
_Noreturn void smp_ap_main(unsigned id){
    unsigned i=slot(id);
    if(i==0||i>=count)for(;;)__asm__ volatile("cli; hlt");
    __asm__ volatile("lidt %0"::"m"(idtr):"memory");
    uintptr_t sp;__asm__ volatile("mov %%rsp,%0":"=r"(sp));
    cpus[i].stack_seen=sp;
    if(sp<=(uintptr_t)stacks[i-1].usable||sp>=(uintptr_t)stacks[i-1].usable+STACK||
       stacks[i-1].usable[0]!=CANARY||ar(0x20)>>24!=id)for(;;)__asm__ volatile("cli; hlt");
    aw(0x320,0x10000);aw(0x350,0x10000);aw(0x360,0x10000);aw(0x370,0x10000);
    aw(0x80,0);aw(0xf0,0x1ff);
    if(!mp_cpu_init(i))for(;;)__asm__ volatile("cli; hlt");
    cpus[i].protections=paging_cpu_features();
    cpu_aux_init(i);
    store(&cpus[i].online,1);
    for(;;){
        if(mp_step(i))continue;
        if(load(&active)&&execute(i))continue;
        mp_idle_wait(i);
    }
}
int smp_start(void){
    if(started)return load(&failed)?-5:0;
    lapic=acpi_local_apic();if(!lapic)return -19;
    unsigned ids[MAX_CPU],n=acpi_cpu_ids(ids,MAX_CPU),bsp=current_id(),j=1;
    if(!n)return -95;
    cpus[0].id=bsp;cpus[0].online=1;
    for(unsigned i=0;i<n;i++)if(ids[i]!=bsp){if(j==MAX_CPU)return -95;cpus[j++].id=ids[i];}
    if(j!=n)return -5;
    cpu_aux_init(0);
    if(n==1){started=1;store(&fast_cpu_index,load(&aux_ready[0]));return 0;}
    if(!page_available())return -95;
    unsigned size=(unsigned)(ap_blob_end-ap_blob_start);
    if(!size||size>4096)return -5;
    count=n;
    for(unsigned i=1;i<count;i++){
        stacks[i-1].usable[0]=CANARY;
        stack_tops[cpus[i].id]=(uintptr_t)stacks[i-1].usable+STACK;
    }
    __asm__ volatile("sidt %0":"=m"(idtr));
    uint8_t *dest=(uint8_t *)(uintptr_t)0x8000;
    for(unsigned i=0;i<size;i++)dest[i]=ap_blob_start[i];
    *(uint64_t *)(dest+(ap_blob_cr3-ap_blob_start))=paging_smp_root();
    *(uint64_t *)(dest+(ap_blob_stacks-ap_blob_start))=(uintptr_t)stack_tops;
    *(uint64_t *)(dest+(ap_blob_entry-ap_blob_start))=(uintptr_t)smp_ap_main;
    if(!paging_smp_trampoline(1))return -5;
    started=1;
    for(unsigned i=1;i<count;i++){
        unsigned id=cpus[i].id;
        if(!send(id,0xc500)||!delay()||!send(id,0x8500)||!delay()||
           !send(id,0x608)||!delay()){store(&failed,1);return -5;}
        if(!load(&cpus[i].online)&&!send(id,0x608)){store(&failed,1);return -5;}
        unsigned bound=LIMIT;while(!load(&cpus[i].online)&&--bound)__asm__ volatile("pause");
        if(!bound){store(&failed,1);return -5;}
    }
    unsigned all=1;for(unsigned i=0;i<count;i++)all&=load(&aux_ready[i]);
    store(&fast_cpu_index,all);
    physical_table_pool_init(count);
    /* All APs have reached C code. Keep trampoline RX (GDT is in it),
       never reuse or overwrite it within this boot. */
    return 0;
}
int smp_run(void){
    if(!started||load(&failed))return -19;
    if(load(&active)||!mp_idle())return -16;
    unsigned before=physical_available();
    lock(&queue_lock);
    job_count=count*4;completed=arrived=gate=atomic_total=locked_total=0;
    for(unsigned i=0;i<count;i++){
        store(&cpus[i].jobs,0);wanted_irqs[i]=load(&cpus[i].irqs)+(i!=0);
        jobs[i]=(struct job){i,0,0};
    }
    for(unsigned i=count;i<job_count;i++)jobs[i]=(struct job){MAX_CPU,1,0};
    store(&active,1);unlock(&queue_lock);
    for(unsigned i=1;i<count;i++)if(!send(cpus[i].id,0x51)){store(&failed,1);store(&gate,1);return -5;}
    /* BSP is already participating at the rendezvous, then releases workers. */
    alloc_probe(0);
    __atomic_fetch_add(&arrived,1,__ATOMIC_ACQ_REL);
    unsigned bound=LIMIT;while(load(&arrived)!=count&&--bound)__asm__ volatile("pause");
    if(!bound){store(&failed,1);store(&gate,1);return -5;}
    /* BSP's pinned job must not enter the barrier a second time. */
    if(!check_probes())store(&failed,1);
    lock(&queue_lock);jobs[0].number=1;unlock(&queue_lock);store(&gate,1);
    free_probe(0);
    while(execute(0)){}
    bound=LIMIT;while(load(&completed)!=job_count&&--bound)__asm__ volatile("pause");
    if(!bound){store(&failed,1);return -5;}
    store(&active,0);
    if(load(&failed)||atomic_total!=job_count*1024||locked_total!=atomic_total)return -5;
    for(unsigned i=0;i<count;i++)if(!load(&cpus[i].jobs)||(i&&(stacks[i-1].usable[0]!=CANARY||load(&cpus[i].irqs)!=wanted_irqs[i])))return -5;
    if(physical_available()!=before)return -5;
    serial("SMP jobs completed: ");console_number(completed);
    serial("\r\nAtomic increments: ");console_number(atomic_total);
    serial("\r\nLocked increments: ");console_number(locked_total);serial("\r\nConcurrent page allocations: ");console_number(count*4);serial("\r\nRemote active address spaces protected: ");console_number(count-1);serial("\r\n");
    return 0;
}
void smp_status(void){
    serial("SMP online: ");console_number(smp_online_count());serial("\r\n");
    for(unsigned i=0;i<count;i++){
        serial("CPU ");console_number(cpus[i].id);serial(load(&cpus[i].online)?" online":" offline");
        serial(" IPIs ");console_number(load(&cpus[i].irqs));serial(" jobs ");console_number(load(&cpus[i].jobs));serial("\r\n");
    }
    for(unsigned i=0;i<count;i++)if(load(&cpus[i].online)){
        serial("CPU protection mask ");console_number(i);serial(": ");console_number(cpus[i].protections);serial("\r\n");
    }
    serial(load(&failed)?"SMP failed\r\n":"SMP kernel work queue only\r\n");
}
int smp_test(void){
    spinlock l={0};unsigned n=0;lock(&l);n++;unlock(&l);
    return !l.held&&__atomic_fetch_add(&n,2,__ATOMIC_SEQ_CST)==1&&n==3;
}

/* Separate IPI vector: do not perturb the original work-queue IRQ counters. */
void smp_tlb_interrupt(void){
    unsigned cpu=smp_cpu_index(),phase=load(&tlb_phase);
    if(cpu&&cpu<MAX_CPU&&phase>=1&&phase<=3){
        paging_invalidate(PROBE);
        if(phase!=3)tlb_seen[cpu]=*(volatile uint64_t *)(uintptr_t)PROBE;
        store(&tlb_ack[cpu],phase);
    }
    if(lapic)aw(0xb0,0);
}
static int shoot(unsigned phase,uint64_t expected){
    for(unsigned i=1;i<count;i++)store(&tlb_ack[i],0);
    store(&tlb_phase,phase);
    for(unsigned i=1;i<count;i++)if(!send(cpus[i].id,0x53))return 0;
    for(unsigned i=1;i<count;i++){
        unsigned bound=LIMIT;
        while(load(&tlb_ack[i])!=phase&&--bound)__asm__ volatile("pause");
        if(!bound||(phase!=3&&tlb_seen[i]!=expected))return 0;
    }
    return 1;
}
int smp_tlb_test(void){
    if(!smp_ready()||count<2)return -19;
    if(tlb_failed||load(&active)||!mp_idle())return -16;
    unsigned before=physical_available();
    uintptr_t a=physical_alloc(),b=physical_alloc();
    if(!a||!b){if(a)physical_free(a);if(b)physical_free(b);return -12;}
    *(uint64_t *)a=0x47484f535431ULL;*(uint64_t *)b=0x47484f535432ULL;
    if(!paging_probe_map(a)||*(volatile uint64_t *)(uintptr_t)PROBE!=*(uint64_t *)a||!shoot(1,*(uint64_t *)a)||
       !paging_probe_map(b)||*(volatile uint64_t *)(uintptr_t)PROBE!=*(uint64_t *)b||!shoot(2,*(uint64_t *)b)||
       !paging_probe_map(0)||!shoot(3,0)){
        /* No frame reuse on incomplete invalidation. */
        tlb_failed=1;return -5;
    }
    store(&tlb_phase,0);
    if(!physical_free(a)||!physical_free(b)||physical_available()!=before)return -5;
    tlb_runs++;
    serial("TLB acknowledged CPUs: ");console_number(count-1);
    serial("\r\nTLB remap and unmap PASS\r\n");return 0;
}
