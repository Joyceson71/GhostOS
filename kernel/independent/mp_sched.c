#include "mp_sched.h"
#include "smp.h"
#include "acpi.h"
#include "process.h"
#include "user.h"
#include "memory.h"
#include "paging.h"
#include "console.h"
#include "elf.h"
#define CPUS 8u
#define TASKS 4u
#define STACK 16384u
#define CANARY 0x4d50545353475044ULL
#define LIMIT 200000000u
#define MAX_SLICES 20u
struct __attribute__((packed)) tss64 {
    uint32_t reserved0;
    uint64_t rsp0,rsp1,rsp2,reserved1,ist[7],reserved2;
    uint16_t reserved3,iomap;
};
_Static_assert(sizeof(struct tss64)==104,"TSS size");
struct __attribute__((packed)) gdtr {uint16_t limit;uint64_t base;};
struct task {
    struct process p;
    unsigned affinity,home,last,dispatches,migrations,mode,migration_pending;
    unsigned owned,prepared,output_len;
    uint8_t fx[512] __attribute__((aligned(16)));
    uint8_t output[256];
};
struct local {
    struct tss64 tss;
    uint64_t gdt[7];
    uintptr_t saved;
    struct task *current;
    unsigned queue[TASKS],length,slices,initialized;
};
static struct local local[CPUS];
static uint64_t entry_stacks[CPUS-1][STACK/8] __attribute__((aligned(4096)));
static struct task tasks[TASKS];
static unsigned guard,active,done,failed,cancel,participants,running,peak,steals,moves;
static unsigned completed_runs,last_peak,last_steals,last_moves;
static uintptr_t lapic;
static struct elf_image batch_image;
static uint8_t batch_code[USER_PAGE],batch_data[USER_PAGE];
static unsigned generic_batch,thread_batch,thread_runs,last_thread_peak;
static uint64_t batch_arg;
static unsigned elf_runs;
static void fx_init(struct task *t){
    /* Sanitized FXSAVE image: all register bytes zero, empty x87 stack. */
    t->fx[0]=0x7f;t->fx[1]=3;t->fx[24]=0x80;t->fx[25]=0x1f;
}
static void fx_restore(struct task *t){__asm__ volatile("fxrstor64 %0"::"m"(t->fx):"memory");}
static void fx_save(struct task *t){__asm__ volatile("fxsave64 %0":"=m"(t->fx)::"memory");}

extern const uint8_t mp_program_start[],mp_program_end[];
extern uint64_t mp_resume(const uint64_t *,uintptr_t *);
extern _Noreturn void mp_leave(uintptr_t,uint64_t);
static unsigned load(unsigned *p){return __atomic_load_n(p,__ATOMIC_ACQUIRE);}
static void store(unsigned *p,unsigned v){__atomic_store_n(p,v,__ATOMIC_RELEASE);}
static void lock(void){while(__atomic_exchange_n(&guard,1,__ATOMIC_ACQUIRE))while(load(&guard))__asm__ volatile("pause");}
static void unlock(void){store(&guard,0);}
static void aw(unsigned o,uint32_t v){*(volatile uint32_t *)(lapic+o)=v;}
static unsigned here(void){return smp_cpu_index();}
int mp_cpu_init(unsigned cpu){
    if(!cpu||cpu>=CPUS)return 0;
    struct local *l=&local[cpu];
    entry_stacks[cpu-1][0]=CANARY;
    l->tss.rsp0=(uintptr_t)entry_stacks[cpu-1]+STACK;
    l->tss.iomap=sizeof l->tss;
    l->gdt[1]=0x00af9b000000ffffULL;l->gdt[2]=0x00cf93000000ffffULL;
    l->gdt[3]=0x00cff3000000ffffULL;l->gdt[4]=0x00affb000000ffffULL;
    uintptr_t base=(uintptr_t)&l->tss;
    l->gdt[5]=103|((base&0xffffffULL)<<16)|(0x89ULL<<40)|((base&0xff000000ULL)<<32);
    l->gdt[6]=base>>32;
    struct gdtr g={sizeof l->gdt-1,(uintptr_t)l->gdt};
    __asm__ volatile("lgdt %0; ltr %%ax"::"m"(g),"a"((uint16_t)0x28):"memory");
    uint16_t tr;__asm__ volatile("str %0":"=r"(tr));
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if((d&((1u<<0)|(1u<<24)|(1u<<25)|(1u<<26)))!=((1u<<0)|(1u<<24)|(1u<<25)|(1u<<26)))return 0;
    uintptr_t cr0,cr4;
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    cr0=(cr0&~12ULL)|0x22;
    __asm__ volatile("mov %0,%%cr0"::"r"(cr0):"memory");
    __asm__ volatile("mov %%cr4,%0":"=r"(cr4));
    cr4=(cr4&~(1ULL<<18))|0x600;
    __asm__ volatile("mov %0,%%cr4"::"r"(cr4):"memory");
    l->initialized=tr==0x28;return l->initialized;
}
static struct user_space *task_space(struct task *t){return thread_batch?&tasks[0].p.space:&t->p.space;}
static int task_access(struct task *t,uint64_t ptr,uint64_t len){
    struct user_space *s=task_space(t);
    return user_access(&t->p,ptr,len,0)||paging_vm_access(s,ptr,len,0)||(thread_batch&&paging_thread_access(s,ptr,len));
}
static struct local *current(void){
    unsigned cpu=here();
    return cpu&&cpu<CPUS&&local[cpu].current?&local[cpu]:0;
}
static int frame_ok(struct local *l,const uint64_t *f,unsigned n){
    return (uintptr_t)f==l->tss.rsp0-n*8;
}
static _Noreturn void leave(struct local *l,uint64_t reason){
    mp_leave(l->saved,reason);
}
int mp_syscall(uint64_t *f){
    struct local *l=current();if(!l)return 0;
    struct process *p=&l->current->p;
    if(!frame_ok(l,f,20)||f[16]!=0x23||f[19]!=0x1b)user_test_fault();
    p->syscalls++;
    switch(f[14]){
        case 0:f[14]=0x4748;break;
        case 1:
            if(f[10]>64||!task_access(l->current,f[9],f[10])){f[14]=(uint64_t)-14;break;}
            f[14]=0;
            for(uint64_t i=0;i<f[10];i++)f[14]+=((const uint8_t *)(uintptr_t)f[9])[i];
            break;
        case 21:{
            struct task *t=l->current;
            uint64_t len=f[10];
            if(len>256||len>sizeof t->output-t->output_len){f[14]=(uint64_t)-28;break;}
            if(len&&!task_access(t,f[9],len)){f[14]=(uint64_t)-14;break;}
            for(unsigned i=0;i<len;i++)t->output[t->output_len++]=((const uint8_t *)(uintptr_t)f[9])[i];
            f[14]=len;break;
        }
        case 2:p->status=f[9];leave(l,0);
        case 3:f[14]=p->pid;break;
        case 4:f[14]=p->preemptions;break;
        case 40:f[14]=here();break;
        case 41:f[14]=paging_vm_heap(task_space(l->current),f[9]);break;
        case 42:f[14]=paging_vm_map(task_space(l->current),f[9],f[10]);break;
        case 43:f[14]=(uint64_t)(int64_t)paging_vm_unmap(task_space(l->current),f[9],f[10]);break;
        case 44:f[14]=p->space.demand_faults;break;
        case 45:f[14]=p->space.cow_faults;break;
        default:f[14]=(uint64_t)-38;break;
    }
    return 1;
}
int mp_page_fault(uint64_t *f){
    struct local *l=current();if(!l)return 0;
    if(!frame_ok(l,f,7)||f[0]!=14||f[3]!=0x23||f[6]!=0x1b)return 0;
    uintptr_t addr;__asm__ volatile("mov %%cr2,%0":"=r"(addr));
    return paging_vm_fault(task_space(l->current),addr,f[1]);
}
void mp_fault(uint64_t *f){
    struct local *l=current();if(!l)return;
    struct process *p=&l->current->p;
    if(!frame_ok(l,f,7)||f[3]!=0x23||f[6]!=0x1b)user_test_fault();
    p->fault_vector=f[0];p->fault_error=f[1];
    if(f[0]==14)__asm__ volatile("mov %%cr2,%0":"=r"(p->fault_address));
    leave(l,1);
}
void mp_timer(uint64_t *f){
    if(!lapic)return;
    aw(0xb0,0);
    if(!(f[16]&3))return;
    struct local *l=current();
    if(!l||!frame_ok(l,f,20)||f[16]!=0x23||f[19]!=0x1b)user_test_fault();
    struct process *p=&l->current->p;
    for(unsigned i=0;i<20;i++)p->context[i]=f[i];
    p->preemptions++;l->slices++;
    leave(l,2);
}
static void enqueue(unsigned cpu,unsigned t){
    struct local *l=&local[cpu];
    if(l->length==TASKS)user_test_fault();
    l->queue[l->length++]=t;tasks[t].home=cpu;
}
static unsigned remove_at(struct local *l,unsigned i){
    unsigned t=l->queue[i];for(unsigned j=i+1;j<l->length;j++)l->queue[j-1]=l->queue[j];l->length--;return t;
}
static unsigned take(unsigned cpu){
    struct local *l=&local[cpu];
    if(l->length)return remove_at(l,0);
    /* Steal only READY work whose affinity admits this CPU. */
    for(unsigned j=1;j<=participants;j++)if(j!=cpu)
        for(unsigned i=0;i<local[j].length;i++){
            unsigned t=local[j].queue[i];
            if((tasks[t].affinity&(1u<<cpu))&&(!tasks[t].migration_pending||tasks[t].last!=cpu)){
                steals++;return remove_at(&local[j],i);
            }
        }
    return TASKS;
}
static unsigned migrate(unsigned cpu,struct task *t){
    unsigned best=cpu;
    for(unsigned i=1;i<=participants;i++)
        if(i!=cpu&&(t->affinity&(1u<<i))&&(best==cpu||local[i].length<local[best].length))best=i;
    return best;
}
static int prepare(struct task *t,unsigned n){
    if(!process_prepare(&t->p,batch_image.code,batch_image.code_size,batch_image.data,
                        batch_image.data_size,batch_image.entry))return 0;
    if(!paging_mp_space(&t->p.space)){(void)process_release(&t->p);return 0;}
    t->p.pid=1000+n;t->p.context[9]=generic_batch?batch_arg:t->mode;
    t->p.context[15]=t->p.entry;t->p.context[16]=0x23;
    t->p.context[17]=0x202;t->p.context[18]=USER_STACK+USER_PAGE;t->p.context[19]=0x1b;
    fx_init(t);t->prepared=1;return 1;
}
int mp_step(unsigned cpu){
    if(!load(&active)||cpu>participants)return 0;
    lock();
    if(!load(&active)||load(&cancel)){unlock();return 0;}
    unsigned n=take(cpu);
    if(n==TASKS){unlock();__asm__ volatile("pause");return 1;}
    struct task *t=&tasks[n];struct local *l=&local[cpu];
    if(__atomic_exchange_n(&t->owned,1,__ATOMIC_ACQUIRE)||!(t->affinity&(1u<<cpu)))user_test_fault();
    if(t->migration_pending&&t->last==cpu)user_test_fault();
    if(t->dispatches&&t->last!=cpu){t->migrations++;moves++;}
    t->migration_pending=0;t->last=cpu;t->dispatches++;
    unlock();
    /* Each worker independently constructs its ELF address space. */
    if(!t->prepared&&!prepare(t,n)){
        lock();t->p.status=12;t->p.state=PROCESS_FAULTED;
        store(&t->owned,0);done++;unlock();return 1;
    }
    if(t->p.state!=PROCESS_READY)user_test_fault();
    lock();t->p.state=PROCESS_RUNNING;
    l->current=t;running++;if(running>peak)peak=running;unlock();
    if(thread_batch?!paging_thread_enter(task_space(t)):!paging_space_enter(task_space(t)))user_test_fault();
    fx_restore(t);
    aw(0x3e0,3);aw(0x320,0x52);aw(0x380,200000);
    uint64_t result=mp_resume(t->p.context,&l->saved);
    aw(0x320,0x10052);aw(0x380,0);
    fx_save(t);
    if(thread_batch?!paging_thread_leave(task_space(t)):!paging_user_leave(task_space(t)))user_test_fault();
    l->saved=0;l->current=0;
    __asm__ volatile("sti; nop; cli":::"memory");
    lock();running--;
    if(entry_stacks[cpu-1][0]!=CANARY)user_test_fault();
    if(result==2&&t->p.preemptions<MAX_SLICES&&!load(&cancel)){
        t->p.state=PROCESS_READY;
        unsigned dest=cpu;
        if(t->p.preemptions==1){dest=migrate(cpu,t);t->migration_pending=dest!=cpu;}
        store(&t->owned,0);enqueue(dest,n);
    }else{
        if(result==0)t->p.state=PROCESS_EXITED;
        else{t->p.state=PROCESS_FAULTED;if(result==2)t->p.status=124;}
        store(&t->owned,0);done++;
    }
    unlock();return 1;
}
static int run_batch(const struct elf_image *image,unsigned generic,uint64_t arg,unsigned threads){
    unsigned online=smp_online_count();
    if(online<2||!smp_ready())return -19;
    if(load(&active)||load(&failed))return -16;
    lapic=acpi_local_apic();if(!lapic)return -19;
    participants=online-1;if(participants>3)participants=3;
    unsigned mask=(1u<<(participants+1))-2;
    unsigned before=physical_available();
    /* Keep the input immutable even if a supervisor timeout returns to
       the shell while a worker is still preparing an address space. */
    batch_image=*image;
    for(unsigned i=0;i<image->code_size;i++)batch_code[i]=image->code[i];
    batch_image.code=batch_code;
    if(image->data){
        for(unsigned i=0;i<image->data_size;i++)batch_data[i]=image->data[i];
        batch_image.data=batch_data;
    }
    generic_batch=generic;batch_arg=arg;thread_batch=threads;
    for(unsigned i=0;i<TASKS;i++){
        struct task *t=&tasks[i];
        *t=(struct task){0};
        t->affinity=generic?mask:i==0?2u:i==1?(participants>=2?4u:2u):mask;
        t->mode=i==2?1:i==3?2:0;
    }
    if(threads){
        if(!prepare(&tasks[0],0))return -12;
        for(unsigned i=1;i<TASKS;i++){
            if(!paging_thread_stack(&tasks[0].p.space,i)){
                if(!process_release(&tasks[0].p))user_test_fault();
                return -12;
            }
            struct task *t=&tasks[i];
            t->p.pid=1000+i;t->p.code=tasks[0].p.code;t->p.data=tasks[0].p.data;
            t->p.entry=batch_image.entry;t->p.state=PROCESS_READY;
            t->p.context[9]=arg;t->p.context[10]=i;
            t->p.context[15]=t->p.entry;t->p.context[16]=0x23;
            t->p.context[17]=0x202;t->p.context[18]=0x40000000ULL+(7+2*i)*USER_PAGE;t->p.context[19]=0x1b;
            fx_init(t);t->prepared=1;
        }
        tasks[0].p.context[10]=0;
    }
    lock();done=running=peak=steals=moves=0;store(&cancel,0);
    for(unsigned i=1;i<=participants;i++)local[i].length=0;
    enqueue(1,0);enqueue(participants>=2?2:1,1);enqueue(1,2);enqueue(1,3);
    store(&active,1);unlock();
    for(unsigned i=1;i<=participants;i++)if(!smp_wake(i)){store(&cancel,1);store(&failed,1);return -5;}
    unsigned bound=LIMIT;
    for(;;){
        lock();unsigned n=done;unlock();
        if(n==TASKS)break;
        if(!--bound){store(&cancel,1);store(&failed,1);return -5;}
        __asm__ volatile("pause");
    }
    lock();store(&active,0);unlock();
    unsigned ok=generic||peak>=(participants>=2?2u:1u);
    for(unsigned i=0;i<TASKS;i++){
        struct task *t=&tasks[i];const uint64_t *d=(const uint64_t *)t->p.data;
        if(__atomic_exchange_n(&t->owned,1,__ATOMIC_ACQUIRE))user_test_fault();
        if(!t->prepared||!t->dispatches||!(t->affinity&(1u<<t->last)))ok=0;
        else if(generic){if(t->p.state!=PROCESS_EXITED||t->p.status)ok=0;}
        else if(!d||d[0]!=t->p.pid)ok=0;
        else if(i<2){if(t->p.state!=PROCESS_EXITED||t->p.status||t->p.preemptions<3||!d[1]||d[2]!=t->last||t->migrations)ok=0;}
        else if(i==2){if(t->p.state!=PROCESS_FAULTED||t->p.fault_vector!=14||t->p.fault_error!=5||t->p.fault_address!=0xc0800000)ok=0;}
        else if(t->p.state!=PROCESS_FAULTED||t->p.status!=124||t->p.preemptions!=MAX_SLICES)ok=0;
        serial("MP task ");console_number(i);serial(" CPU ");console_number(t->last);
        serial(" slices ");console_number(t->p.preemptions);serial(" migrations ");console_number(t->migrations);
        serial(" status ");console_number(t->p.status);serial("\r\n");
        if(generic){
            serial("VM demand: ");console_number(t->p.space.demand_faults);serial(" COW: ");console_number(t->p.space.cow_faults);serial("\r\n");
            if(t->output_len)console_text(t->output,t->output_len);
            if(t->p.state==PROCESS_FAULTED){serial("MP fault vector ");console_number(t->p.fault_vector);serial("\r\n");}
        }
        if(!threads&&!process_release(&t->p))user_test_fault();
        store(&t->owned,0);
    }
    if(threads){
        last_thread_peak=tasks[0].p.space.thread_peak;
        if(!process_release(&tasks[0].p))user_test_fault();
        for(unsigned i=1;i<TASKS;i++)tasks[i].p=(struct process){0};
    }
    if(!generic&&participants>=2&&(!moves||!tasks[3].migrations))ok=0;
    if(physical_available()!=before)ok=0;
    last_peak=peak;last_steals=steals;last_moves=moves;
    if(ok){if(threads)thread_runs++;else if(generic)elf_runs++;else completed_runs++;}
    mp_status();return ok?0:-5;
}
int mp_run(void){
    static const uint8_t data[32]={0};
    struct elf_image e={mp_program_start,data,(uintptr_t)mp_program_end-(uintptr_t)mp_program_start,sizeof data,USER_CODE};
    return run_batch(&e,0,0,0);
}
int mp_run_elf(const uint8_t *image,unsigned size,uint64_t arg){
    struct elf_image e;
    if(!elf_validate(image,size,&e))return -8;
    return run_batch(&e,1,arg,0);
}
int mp_run_threads(const uint8_t *image,unsigned size,uint64_t arg){
    struct elf_image e;
    if(!elf_validate(image,size,&e))return -8;
    return run_batch(&e,1,arg,1);
}
void mp_status(void){
    serial("MP batches: ");console_number(completed_runs);
    serial("\r\nMP concurrent contexts: ");console_number(last_peak);
    serial("\r\nMP migrations: ");console_number(last_moves);
    serial("\r\nMP stolen tasks: ");console_number(last_steals);serial("\r\n");
    serial("MP ELF batches: ");console_number(elf_runs);serial("\r\nMP thread batches: ");console_number(thread_runs);serial("\r\nMP shared root peak: ");console_number(last_thread_peak);serial("\r\nMP AP userspace (restricted ABI)\r\n");
}
int mp_test(void){
    if(sizeof(struct tss64)!=104||TASKS>4||((uintptr_t)tasks[0].fx&15))return 0;
    unsigned before=physical_available();
    uintptr_t code=physical_alloc(),stack=physical_alloc();
    struct user_space space={0};
    if(!code||!stack||!paging_space_create(&space,code,stack,0)||!paging_space_enter(&space))return 0;
    if(paging_space_destroy(&space)||paging_space_shared(&space,code)||paging_space_enter(&space))return 0;
    if(!paging_user_leave(&space)||!paging_space_destroy(&space)||
       !physical_free(code)||!physical_free(stack)||physical_free(stack))return 0;
    return physical_available()==before;
}

int mp_idle(void){return !load(&active)&&!load(&failed);}
