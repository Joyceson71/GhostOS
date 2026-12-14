#include "mp_sched.h"
#include "smp.h"
#include "acpi.h"
#include "process.h"
#include "user.h"
#include "memory.h"
#include "paging.h"
#include "console.h"
#include "elf.h"
#include "sdk/include/ghost_start.h"
#define CPUS 8u
#define TASKS 4u
#define ISOLATED_MAX 16u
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
    unsigned live,generation,joined,joiner,wait_kind,wait_target,woken,cancel_requested;
    uint64_t wait_addr,wait_result,tls;
    unsigned pid,parent,image,signal_pending,terminate_signal;
    uint64_t argument;
    struct ap_files files;
    struct elf_module modules[ELF_MODULES];
    unsigned module_mask,randomized,pending_library;
    struct ghost_startup startup,pending_startup;
    uint8_t fx[512] __attribute__((aligned(16)));
    uint8_t output[256];
};
struct local {
    struct tss64 tss;
    uint64_t gdt[7];
    uintptr_t saved;
    struct task *current;
    unsigned slices,initialized;
};
static struct local local[CPUS] __attribute__((aligned(64)));
/* Independent runqueue locks: producers hold lifecycle -> queue;
 * consumers claim ownership inside one queue then drop its lock
 * before acquiring lifecycle. No queue -> lifecycle lock nesting. */
struct __attribute__((aligned(64))) runqueue {
    unsigned guard,length,eligible;
    unsigned tasks[ISOLATED_MAX];
};
static struct runqueue queues[CPUS];
static unsigned sleeping[CPUS];
static struct __attribute__((aligned(64))) {uint64_t skips,halts,dispatches;} perf[CPUS];
static unsigned rq_length(unsigned cpu){return __atomic_load_n(&queues[cpu].length,__ATOMIC_ACQUIRE);}
static void rq_lock(struct runqueue *q){
    while(__atomic_exchange_n(&q->guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&q->guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void rq_unlock(struct runqueue *q){__atomic_store_n(&q->guard,0,__ATOMIC_RELEASE);}
static struct {uint8_t guard[4096];uint64_t usable[STACK/8];} entry_stacks[CPUS-1] __attribute__((aligned(4096)));
int mp_sched_guards(void){
    for(unsigned i=0;i<sizeof entry_stacks/sizeof entry_stacks[0];i++)
        if(!paging_kernel_guard((uintptr_t)entry_stacks[i].guard))return 0;
    return 1;
}
static struct task tasks[ISOLATED_MAX];
static unsigned guard,active,done,failed,cancel,participants,running,peak,steals,moves;
static unsigned ready_for(unsigned cpu){
    for(unsigned c=1;c<=participants;c++)
        if(__atomic_load_n(&queues[c].eligible,__ATOMIC_SEQ_CST)&(1u<<cpu))return 1;
    return 0;
}
static unsigned completed_runs,last_peak,last_steals,last_moves,scale_runs;
static uintptr_t lapic;
static struct elf_image batch_image;
static uint8_t batch_code[ELF_SEG_MAX],batch_data[ELF_SEG_MAX];
static unsigned generic_batch,thread_batch,thread_runs,last_thread_peak;
static uint64_t batch_arg;
static unsigned elf_runs,life_runs,live_count,created_count,joined_count,blocked_count,wake_count;
static unsigned last_created,last_joined,last_blocked,last_wakes;
static uint64_t mutex_addr[8];
static unsigned mutex_owner[8];
enum {WAIT_NONE,WAIT_JOIN,WAIT_FUTEX,WAIT_MUTEX,WAIT_COND,WAIT_PROCESS};
static unsigned proc_batch,proc_runs,next_pid=10000,spawned,execs,reaped,orphans,signals,root_status,orphan_failures;
static unsigned last_spawned,last_execs,last_reaped,last_orphans,last_signals;
static struct elf_image catalog[2],path_image[TASKS];
static uint8_t path_bytes[TASKS][16384];
static uint8_t library_file[ELF_MODULES][16384];
static struct elf_source libraries[ELF_MODULES];
static struct elf_image runtime_plan[TASKS];
static unsigned cache_before,last_cache_hits;
static uint8_t mapping_bytes[TASKS][16384];
static uint8_t catalog_code[USER_PAGE],catalog_data[USER_PAGE],catalog_file[16384];
static uint8_t proc_output[65*256];
static unsigned proc_output_len;
static void finish_process(unsigned i);
static int replace_image(struct task *t,unsigned image,uint64_t arg);

#define NO_SLOT TASKS
#define LIFE_CREATES 64u
#define LIFE_DISPATCHES 256u
#define TLS_MSR 0xc0000100u
static void fs_base(uint64_t v){__asm__ volatile("wrmsr"::"c"(TLS_MSR),"a"((uint32_t)v),"d"((uint32_t)(v>>32)):"memory");}
static void enqueue(unsigned cpu,unsigned t);
static void wake_task(unsigned i,uint64_t result);
static void thread_context(unsigned i,uintptr_t entry,uint64_t arg);
static unsigned index_of(struct task *t){return (unsigned)(t-tasks);}
static int lifecycle(void){return thread_batch==2;}
static int managed(void){return lifecycle()||proc_batch;}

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
extern uintptr_t kernel_emergency_top(unsigned,unsigned);
int mp_cpu_init(unsigned cpu){
    if(!cpu||cpu>=CPUS)return 0;
    struct local *l=&local[cpu];
    entry_stacks[cpu-1].usable[0]=CANARY;
    l->tss.rsp0=(uintptr_t)entry_stacks[cpu-1].usable+STACK;
    l->tss.iomap=sizeof l->tss;for(unsigned i=0;i<3;i++)l->tss.ist[i]=kernel_emergency_top(cpu,i+1);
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
    cr4=(cr4&~((1ULL<<18)|(1ULL<<16)))|0x600;
    __asm__ volatile("mov %0,%%cr4"::"r"(cr4):"memory");
    (void)paging_cpu_harden();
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
/* All synchronization metadata is protected by the scheduler lock.
 * The user word is only an atomic futex predicate, never a kernel pointer.
 * Restrict keys to aligned words in the permanently mapped shared data page. */
static int key_ok(uint64_t a){
    return tasks[0].p.data&&a>=USER_DATA&&a<=USER_DATA+0xe00-4&&!(a&3);
}
static unsigned handle(unsigned i){return (tasks[i].generation<<3)|i;}
static unsigned lookup(uint64_t h){
    unsigned i=(unsigned)(h&7);
    return i<TASKS&&h==handle(i)&&tasks[i].live&&!tasks[i].joined?i:NO_SLOT;
}
static int terminal(struct task *t){return t->p.state==PROCESS_EXITED||t->p.state==PROCESS_FAULTED;}
static unsigned mutex_find(uint64_t addr,unsigned create){
    unsigned empty=8;
    for(unsigned i=0;i<8;i++){
        if(mutex_addr[i]==addr)return i;
        if(!mutex_addr[i]&&empty==8)empty=i;
    }
    if(create&&empty<8){mutex_addr[empty]=addr;mutex_owner[empty]=NO_SLOT;return empty;}
    return 8;
}
static void mutex_release(unsigned m){
    mutex_owner[m]=NO_SLOT;
    for(unsigned i=0;i<TASKS;i++)if(tasks[i].live&&tasks[i].wait_kind==WAIT_MUTEX&&tasks[i].wait_target==m&&!tasks[i].woken){
        mutex_owner[m]=i;wake_task(i,0);break;
    }
}
static unsigned wake_key(unsigned kind,uint64_t addr,unsigned max){
    unsigned n=0;
    for(unsigned i=0;i<TASKS&&n<max;i++)if(tasks[i].live&&tasks[i].wait_kind==kind&&tasks[i].wait_addr==addr&&!tasks[i].woken){
        if(kind==WAIT_COND){
            unsigned m=tasks[i].wait_target;
            if(mutex_owner[m]==NO_SLOT){mutex_owner[m]=i;wake_task(i,0);}
            else {tasks[i].wait_kind=WAIT_MUTEX;tasks[i].wait_addr=0;}
        }else wake_task(i,0);
        n++;
    }
    return n;
}
static _Noreturn void block_task(struct local *l,uint64_t *f,unsigned kind,uint64_t addr,unsigned target){
    struct task *t=l->current;
    for(unsigned i=0;i<20;i++)t->p.context[i]=f[i];
    t->wait_kind=kind;t->wait_addr=addr;t->wait_target=target;t->woken=0;
    blocked_count++;
    unlock();leave(l,3);
}
static uint64_t life_call(struct local *l,uint64_t *f){
    struct task *t=l->current;unsigned self=index_of(t);
    uint64_t a=f[9],b=f[10],rc=(uint64_t)-22;
    unsigned op=(unsigned)f[14];
    if(!lifecycle())return (uint64_t)-38;
    lock();
    switch(op){
        case 46: /* thread create: entry within actual ELF text, argument */
            if(a<USER_CODE||a>=USER_CODE+batch_image.code_size)break;
            rc=(uint64_t)-11;
            if(created_count>=LIFE_CREATES)break;
            for(unsigned i=1;i<TASKS;i++)if(!tasks[i].live||tasks[i].joined){
                struct task *q=&tasks[i];
                if(q->generation>=0x1fffffffu)continue;
                unsigned gen=q->generation+1;
                *q=(struct task){0};q->generation=gen;
                for(unsigned j=0;j<64;j++)((uint8_t *)tasks[0].p.data)[0xe00+i*64+j]=0;
                if(!paging_user_zero(0x40000000ULL+(6+2*i)*USER_PAGE,USER_PAGE))user_test_fault();
                thread_context(i,a,b);
                q->live=1;q->joiner=NO_SLOT;live_count++;created_count++;
                enqueue(here(),i);rc=handle(i);break;
            }
            break;
        case 47: { /* single-consumer join, status in return value */
            unsigned i=lookup(a);
            if(i==NO_SLOT){rc=(uint64_t)-3;break;}
            if(i==self||i==0){rc=(uint64_t)-35;break;}
            if(tasks[i].joiner!=NO_SLOT){rc=(uint64_t)-16;break;}
            /* Reject cycles in join dependency graph. */
            unsigned j=i;
            for(unsigned n=0;n<TASKS&&tasks[j].wait_kind==WAIT_JOIN&&!tasks[j].woken;n++){
                j=tasks[j].wait_target;
                if(j==self){rc=(uint64_t)-35;goto finish;}
            }
            if(terminal(&tasks[i])){
                rc=tasks[i].p.status;tasks[i].joined=1;joined_count++;break;
            }
            tasks[i].joiner=self;
            block_task(l,f,WAIT_JOIN,0,i);
        }
        case 48: { /* futex wait(expected): compare and publish wait under lock */
            uint32_t value;
            if(!key_ok(a)||b>UINT32_MAX){rc=(uint64_t)-14;break;}
            if(!paging_user_atomic32(a,&value)){rc=(uint64_t)-14;break;}
            if(value!=(uint32_t)b){rc=(uint64_t)-11;break;}
            block_task(l,f,WAIT_FUTEX,a,0);
        }
        case 49:
            if(!key_ok(a)||!b||b>TASKS){rc=(uint64_t)-22;break;}
            rc=wake_key(WAIT_FUTEX,a,(unsigned)b);break;
        case 50: { /* mutex lock */
            if(!key_ok(a)){rc=(uint64_t)-14;break;}
            unsigned m=mutex_find(a,1);
            if(m==8){rc=(uint64_t)-28;break;}
            if(mutex_owner[m]==self){rc=(uint64_t)-35;break;}
            if(mutex_owner[m]==NO_SLOT){mutex_owner[m]=self;rc=0;break;}
            block_task(l,f,WAIT_MUTEX,0,m);
        }
        case 51: {
            if(!key_ok(a)){rc=(uint64_t)-14;break;}
            unsigned m=mutex_find(a,0);
            if(m==8||mutex_owner[m]!=self){rc=(uint64_t)-1;break;}
            mutex_release(m);rc=0;break;
        }
        case 52: { /* cond wait atomically drops mutex; returns holding it */
            if(!key_ok(a)||!key_ok(b)||a==b){rc=(uint64_t)-14;break;}
            unsigned m=mutex_find(b,0);
            if(m==8||mutex_owner[m]!=self){rc=(uint64_t)-1;break;}
            mutex_release(m);
            block_task(l,f,WAIT_COND,a,m);
        }
        case 53:
            if(!key_ok(a)||!b||b>TASKS){rc=(uint64_t)-22;break;}
            rc=wake_key(WAIT_COND,a,(unsigned)b);break;
        case 54: /* FS base limited to current thread's reserved TLS area */
            if(a==0){t->tls=0;fs_base(0);rc=0;break;}
            if(a!=0x40004000ULL+0xe00+self*64){rc=(uint64_t)-14;break;}
            t->tls=a;fs_base(a);rc=0;break;
        case 55:rc=t->tls;break;
        case 56:rc=handle(self);break;
        case 57: /* cooperative yield, does not consume timer slice */
            for(unsigned i=0;i<20;i++)t->p.context[i]=f[i];
            t->p.context[14]=0;unlock();leave(l,4);
        case 58: { /* deferred cancellation at a scheduler boundary */
            unsigned i=lookup(a);
            if(i==NO_SLOT||terminal(&tasks[i])){rc=(uint64_t)-3;break;}
            if(i==self||i==0){rc=(uint64_t)-1;break;}
            struct task *q=&tasks[i];
            q->cancel_requested=1;
            if(q->p.state==PROCESS_BLOCKED&&!load(&q->owned)){
                if(q->wait_kind==WAIT_JOIN&&!q->woken)
                    tasks[q->wait_target].joiner=NO_SLOT;
                wake_task(i,125);
            }
            rc=0;break;
        }
        default:rc=(uint64_t)-38;break;
    }
finish:
    unlock();return rc;
}
/* Process IDs never repeat during a boot. Only direct parents may
 * wait or signal children; the manager adopts orphans. */
static unsigned child_slot(unsigned parent,uint64_t pid){
    for(unsigned i=1;i<TASKS;i++)
        if(tasks[i].live&&!tasks[i].joined&&tasks[i].parent==parent&&tasks[i].pid==pid)return i;
    return NO_SLOT;
}
static uint64_t wait_value(struct task *t){return ((uint64_t)t->pid<<32)|(uint32_t)t->p.status;}
static void reap_process(unsigned i){
    if(tasks[i].joined||!terminal(&tasks[i]))user_test_fault();
    tasks[i].joined=1;reaped++;
}
static int load_path(struct task *t,unsigned slot,uint64_t ptr,uint64_t len){
    int n=ap_vfs_image(&t->p,&t->files,ptr,len,path_bytes[slot],sizeof path_bytes[slot]);
    if(n<0)return n;
    return elf_validate(path_bytes[slot],(unsigned)n,&path_image[slot])&&(!path_image[slot].dynamic||elf_link(&path_image[slot],libraries))?0:-8;
}
static int startup_valid(const struct ghost_startup *s){
    if(!s->argc||s->argc>GHOST_ARG_MAX||s->envc>GHOST_ENV_MAX||s->argv[0][0]!='/')return 0;
    for(unsigned i=0;i<s->argc+s->envc;i++){
        const char *v=i<s->argc?s->argv[i]:s->env[i-s->argc];
        unsigned j=0,eq=0;
        for(;j<GHOST_STR_MAX&&v[j];j++){
            if(v[j]<32||v[j]>126)return 0;
            if(i>=s->argc&&!eq){
                if(v[j]=='='&&j)eq=j;
                else if(!((v[j]>='a'&&v[j]<='z')||(v[j]>='A'&&v[j]<='Z')||v[j]=='_'||(j&&v[j]>='0'&&v[j]<='9')))return 0;
            }
        }
        if(j==GHOST_STR_MAX||(i>=s->argc&&!eq))return 0;
        if(i>=s->argc)for(unsigned k=0;k<i-s->argc;k++){
            unsigned z=0;while(z<eq&&s->env[k][z]==v[z])z++;
            if(z==eq&&s->env[k][z]=='=')return 0;
        }
    }
    return 1;
}
static int copy_startup(struct task *t,uint64_t ptr,uint64_t size,struct ghost_startup *out){
    if(size!=sizeof *out)return -22;
    if(!task_access(t,ptr,size))return -14;
    if(!paging_copy_from(out,ptr,size))return -14;
    return startup_valid(out)?0:-22;
}
static unsigned path_len(const char *p){unsigned n=0;while(p[n])n++;return n;}
/* Load using a validated kernel-owned path snapshot, never a second user read. */
static int load_start_path(struct task *t,unsigned slot,const struct ghost_startup *s){
    int n=ap_vfs_kimage(&t->files,s->argv[0],path_len(s->argv[0]),path_bytes[slot],sizeof path_bytes[slot]);
    if(n<0)return n;
    return elf_validate(path_bytes[slot],(unsigned)n,&path_image[slot])&&(!path_image[slot].dynamic||elf_link(&path_image[slot],libraries))?0:-8;
}
static int copy_library_name(struct task *t,uint64_t ptr,uint64_t n,char *name){
    if(!n||n>63)return -22;
    if(!task_access(t,ptr,n))return -14;
    if(!paging_copy_from(name,ptr,n))return -14;
    for(unsigned i=0;i<n;i++){
        char c=name[i];
        if(c<33||c>126)return -22;
        name[i]=c;
    }
    name[n]=0;return 0;
}
static void remember_modules(struct task *t,const struct elf_image *e){
    t->module_mask=e->module_mask;t->randomized=e->randomized;
    for(unsigned i=0;i<ELF_MODULES;i++)t->modules[i]=e->modules[i];
}
static uint64_t library_call(struct local *l,uint64_t *f){
    if(!proc_batch)return (uint64_t)-38;
    struct task *t=l->current;unsigned slot=index_of(t);
    char name[64];int rc;
    if(f[14]==78)return t->randomized;
    if(f[14]==77){
        if(!f[9]||f[9]>ELF_MODULES||!(t->module_mask&(1u<<(f[9]-1))))return (uint64_t)-9;
        rc=copy_library_name(t,f[10],f[11],name);if(rc)return (uint64_t)(int64_t)rc;
        unsigned id=(unsigned)f[9]-1;
        uint64_t v=elf_library_symbol(libraries,&t->modules[id],id,name);
        return v?v:(uint64_t)-2;
    }
    rc=copy_library_name(t,f[9],f[10],name);if(rc)return (uint64_t)(int64_t)rc;
    int id=elf_library_id(name);if(id<0)return (uint64_t)-2;
    if(t->module_mask&(1u<<id))return (unsigned)id+1;
    if(t->module_mask)return (uint64_t)-16;
    if(!elf_library_plan(&runtime_plan[slot],libraries,(unsigned)id))return (uint64_t)-8;
    for(unsigned i=0;i<20;i++)t->p.context[i]=f[i];
    t->pending_library=(unsigned)id;leave(l,7);
}
static uint64_t proc_call(struct local *l,uint64_t *f){
    if(!proc_batch)return (uint64_t)-38;
    struct task *t=l->current;unsigned self=index_of(t);
    uint64_t a=f[9],b=f[10],rc=(uint64_t)-22;
    lock();
    switch(f[14]){
        case 73: /* spawn with argv/env */
        case 66: /* spawn from a pathname */
        case 59: /* spawn immutable catalog image, argument */
            if(f[14]==59&&a>=2){rc=(uint64_t)-2;break;}
            rc=(uint64_t)-11;
            if(spawned>=LIFE_CREATES||next_pid>=0x7fffffffu)break;
            for(unsigned i=1;i<TASKS;i++)if(!tasks[i].live||tasks[i].joined){
                unsigned full=f[14]==73,path=f[14]==66||full;
                struct ghost_startup launch=t->startup;
                if(full){int r=copy_startup(t,a,b,&launch);if(!r)r=load_start_path(t,i,&launch);if(r){rc=(uint64_t)(int64_t)r;break;}}
                else if(path){int r=load_path(t,i,a,b);if(r){rc=(uint64_t)(int64_t)r;break;}}
                struct task *q=&tasks[i];
                *q=(struct task){0};q->live=1;q->pid=next_pid++;
                if(!ap_vfs_inherit(&q->files,&t->files))user_test_fault();
                q->parent=t->pid;q->image=path?2:(unsigned)a;q->argument=full?launch.argument:path?f[11]:b;
                q->startup=launch;q->startup.argument=q->argument;
                q->affinity=(1u<<(participants+1))-2;
                live_count++;spawned++;enqueue(here(),i);rc=q->pid;break;
            }
            break;
        case 74: /* exec with argv/env */
        case 67: /* exec pathname */
        case 60: /* exec: replace image on kernel CR3, preserve identity */
            if(f[14]==60&&a>=2){rc=(uint64_t)-2;break;}
            for(unsigned i=0;i<20;i++)t->p.context[i]=f[i];
            t->pending_startup=t->startup;
            if(f[14]==74){
                int r=copy_startup(t,a,b,&t->pending_startup);
                if(!r)r=load_start_path(t,self,&t->pending_startup);
                if(r){rc=(uint64_t)(int64_t)r;break;}
                t->image=2;t->argument=t->pending_startup.argument;
            }else if(f[14]==67){
                int r=load_path(t,self,a,b);if(r){rc=(uint64_t)(int64_t)r;break;}
                t->image=2;t->argument=f[11];
            }else{t->image=(unsigned)a;t->argument=b;}
            t->pending_startup.argument=t->argument;
            unlock();leave(l,6);
        case 61: { /* waitpid: zero = any direct child; bit 0 = nonblocking */
            if(b>1)break;
            unsigned exists=0;
            for(unsigned i=1;i<TASKS;i++){
                struct task *q=&tasks[i];
                if(!q->live||q->joined||q->parent!=t->pid||(a&&q->pid!=a))continue;
                exists=1;
                if(terminal(q)){rc=wait_value(q);reap_process(i);goto out;}
            }
            if(!exists){rc=(uint64_t)-10;break;}
            if(b){rc=0;break;}
            block_task(l,f,WAIT_PROCESS,a,0);
        }
        case 62: { /* signal direct child or self */
            unsigned i=a==t->pid?self:child_slot(t->pid,a);
            if(i==NO_SLOT||terminal(&tasks[i])){rc=(uint64_t)-3;break;}
            if(b!=0&&b!=9&&b!=15&&b!=10)break;
            if(__atomic_load_n(&tasks[i].files.uid,__ATOMIC_ACQUIRE)!=t->files.uid){rc=(uint64_t)-1;break;}
            struct task *q=&tasks[i];
            if(b){
                signals++;
                if(b==10)q->signal_pending=1;
                else {
                    if(!q->terminate_signal||b==9)q->terminate_signal=(unsigned)b;
                    if(q->p.state==PROCESS_BLOCKED&&!load(&q->owned))wake_task(i,(uint64_t)-4);
                }
            }
            rc=0;break;
        }
        case 63:rc=t->parent;break;
        case 64:rc=t->signal_pending?10:0;t->signal_pending=0;break;
        case 65:
            for(unsigned i=0;i<20;i++)t->p.context[i]=f[i];
            t->p.context[14]=0;unlock();leave(l,4);
        default:rc=(uint64_t)-38;break;
    }
out:
    unlock();return rc;
}
int mp_syscall(uint64_t *f){
    struct local *l=current();if(!l)return 0;
    struct process *p=&l->current->p;
    if(!frame_ok(l,f,20)||f[16]!=0x23||f[19]!=0x1b)user_test_fault();
    p->syscalls++;
    if(f[14]>=46&&f[14]<=58){f[14]=life_call(l,f);return 1;}
    if((f[14]>=59&&f[14]<=67)||f[14]==73||f[14]==74){f[14]=proc_call(l,f);return 1;}
    if(proc_batch&&((f[14]>=12&&f[14]<=16)||f[14]==19||f[14]==20||f[14]==29||(f[14]>=68&&f[14]<=71))){
        f[14]=(uint64_t)ap_vfs_call(p,&l->current->files,f[14],f[9],f[10],f[11]);return 1;
    }
    if(proc_batch&&f[14]>=83&&f[14]<=86){
        struct task *t=l->current;unsigned slot=index_of(t);
        if(f[14]==83){
            int n=ap_vfs_image(p,&t->files,f[9],f[10],mapping_bytes[slot],sizeof mapping_bytes[slot]);
            f[14]=n<0?(uint64_t)(int64_t)n:paging_vm_file_lazy(&p->space,mapping_bytes[slot],(unsigned)n);
        }else if(f[14]==86){
            f[14]=f[9]<2?physical_zone_available((unsigned)f[9]):f[9]==2?physical_pressure():(uint64_t)-22;
        }else{
            char name[64];int rc=f[10]>31?-22:copy_library_name(t,f[9],f[10],name);
            if(!rc)for(unsigned i=0;name[i];i++)
                if(!((name[i]>='a'&&name[i]<='z')||(name[i]>='A'&&name[i]<='Z')||(name[i]>='0'&&name[i]<='9')||name[i]=='_'||name[i]=='-')){rc=-22;break;}
            if(rc)f[14]=(uint64_t)(int64_t)rc;
            else if(f[14]==84)f[14]=paging_named_map(&p->space,name,t->files.uid,f[11]);
            else f[14]=(uint64_t)(int64_t)paging_named_unlink(name,t->files.uid);
        }
        return 1;
    }
    if(proc_batch&&f[14]>=79&&f[14]<=82){
        struct task *t=l->current;unsigned slot=index_of(t);
        if(f[14]==79)f[14]=(uint64_t)(int64_t)paging_vm_protect(&p->space,f[9],f[10],f[11]);
        else if(f[14]==80){
            int n=ap_vfs_image(p,&t->files,f[9],f[10],mapping_bytes[slot],sizeof mapping_bytes[slot]);
            f[14]=n<0?(uint64_t)(int64_t)n:paging_vm_file(&p->space,mapping_bytes[slot],(unsigned)n);
        }else if(f[14]==81)f[14]=paging_vm_shared(&p->space,f[9]);
        else {
            for(unsigned i=0;i<20;i++)p->context[i]=f[i];
            leave(l,8);
        }
        return 1;
    }
    if(f[14]>=76&&f[14]<=78){f[14]=library_call(l,f);return 1;}
    if(f[14]==GHOST_ABI_QUERY&&proc_batch){f[14]=GHOST_ABI_REVISION;return 1;}
    if(f[14]==72&&proc_batch){
        struct task *t=l->current;
        uint64_t ptr=f[9],n=f[10];
        if(n!=sizeof t->startup)f[14]=(uint64_t)-22;
        else if(!user_access(p,ptr,n,1)&&!paging_vm_access(&p->space,ptr,n,1))f[14]=(uint64_t)-14;
        else f[14]=paging_copy_to(ptr,&t->startup,n)?0:(uint64_t)-14;
        return 1;
    }
    switch(f[14]){
        case 0:f[14]=0x4748;break;
        case 1: {
            uint8_t buf[64];
            if(f[10]>64||!task_access(l->current,f[9],f[10])){f[14]=(uint64_t)-14;break;}
            f[14]=0;
            if(!paging_copy_from(buf,f[9],f[10])){f[14]=(uint64_t)-14;break;}
            for(uint64_t i=0;i<f[10];i++)f[14]+=buf[i];
            break;
        }
        case 21:{
            struct task *t=l->current;
            uint64_t len=f[10];
            if(len>256||len>sizeof t->output-t->output_len){f[14]=(uint64_t)-28;break;}
            if(len&&!task_access(t,f[9],len)){f[14]=(uint64_t)-14;break;}
            if(!paging_copy_from(t->output+t->output_len,f[9],len)){f[14]=(uint64_t)-14;break;}
            t->output_len+=(unsigned)len;
            f[14]=len;break;
        }
        case 2:p->status=managed()?f[9]&255:f[9];leave(l,0);
        case 3:f[14]=p->pid;break;
        case 4:f[14]=p->preemptions;break;
        case 40:f[14]=here();break;
        case 87:f[14]=paging_cpu_features();break;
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
    return paging_stack_fault(task_space(l->current),addr,f[1],f[5])||paging_vm_fault(task_space(l->current),addr,f[1]);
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
/* Queue lock held. Task affinity and migration fields are immutable
 * while queued. Publish per-queue eligibility without a global scan. */
static void publish_queue(struct runqueue *q){
    unsigned mask=0;
    for(unsigned i=0;i<q->length;i++){
        struct task *t=&tasks[q->tasks[i]];
        mask|=t->affinity&~(t->migration_pending?(1u<<t->last):0u);
    }
    unsigned old=__atomic_exchange_n(&q->eligible,mask,__ATOMIC_SEQ_CST);
    if(!load(&active))return;
    unsigned wake=mask&~old;
    for(unsigned c=1;c<=participants;c++)
        if((wake&(1u<<c))&&__atomic_load_n(&sleeping[c],__ATOMIC_SEQ_CST))
            if(!smp_sched_wake(c))user_test_fault();
}
static void enqueue(unsigned cpu,unsigned t){
    struct runqueue *q=&queues[cpu];rq_lock(q);
    if(q->length==ISOLATED_MAX)user_test_fault();
    q->tasks[q->length]=t;tasks[t].home=cpu;
    __atomic_store_n(&q->length,q->length+1,__ATOMIC_RELEASE);
    publish_queue(q);rq_unlock(q);
}
/* Ownership is acquired before removing the queue entry. This ordering
 * lets the supervisor's queued-then-owned deadlock check see the task
 * in at least one category even while a worker awaits lifecycle lock. */
static unsigned take_from(unsigned source,unsigned cpu){
    struct runqueue *q=&queues[source];rq_lock(q);
    if(!load(&active)||load(&cancel)){rq_unlock(q);return ISOLATED_MAX;}
    for(unsigned i=0;i<q->length;i++){
        unsigned n=q->tasks[i];struct task *t=&tasks[n];
        if(!(t->affinity&(1u<<cpu))||(t->migration_pending&&t->last==cpu))continue;
        if(__atomic_exchange_n(&t->owned,1,__ATOMIC_ACQ_REL))user_test_fault();
        for(unsigned j=i+1;j<q->length;j++)q->tasks[j-1]=q->tasks[j];
        __atomic_store_n(&q->length,q->length-1,__ATOMIC_RELEASE);
        publish_queue(q);rq_unlock(q);return n;
    }
    rq_unlock(q);return ISOLATED_MAX;
}
static unsigned take(unsigned cpu,unsigned *stolen){
    unsigned n=take_from(cpu,cpu);
    if(n!=ISOLATED_MAX)return n;
    for(unsigned j=1;j<=participants;j++)if(j!=cpu&&
        (__atomic_load_n(&queues[j].eligible,__ATOMIC_ACQUIRE)&(1u<<cpu))){
        n=take_from(j,cpu);if(n!=ISOLATED_MAX){*stolen=1;return n;}
    }
    return ISOLATED_MAX;
}
static unsigned migrate(unsigned cpu,struct task *t){
    unsigned best=cpu;
    for(unsigned i=1;i<=participants;i++)
        if(i!=cpu&&(t->affinity&(1u<<i))&&(best==cpu||rq_length(i)<rq_length(best)))best=i;
    return best;
}
static int prepare(struct task *t,unsigned n){
    const struct elf_image *e=proc_batch?(t->image==2?&path_image[n]:&catalog[t->image]):&batch_image;
    struct elf_image linked;
    if(e->dynamic){linked=*e;if(!elf_link(&linked,libraries))return 0;e=&linked;}
    if(!process_prepare_image(&t->p,e))return 0;
    if(proc_batch)remember_modules(t,e);
    if(!paging_mp_space(&t->p.space)){(void)process_release(&t->p);return 0;}
    t->p.pid=proc_batch?t->pid:1000+n;t->p.context[9]=proc_batch?t->argument:generic_batch?batch_arg:t->mode;
    t->p.context[15]=t->p.entry;t->p.context[16]=0x23;
    t->p.context[17]=0x202;t->p.context[18]=paging_stack_top(&t->p.space);t->p.context[19]=0x1b;
    fx_init(t);t->prepared=1;return 1;
}
static void thread_context(unsigned i,uintptr_t entry,uint64_t arg){
    struct task *t=&tasks[i];
    t->affinity=(1u<<(participants+1))-2;
    t->p.pid=1000+i;t->p.code=tasks[0].p.code;t->p.data=tasks[0].p.data;
    t->p.entry=entry;t->p.state=PROCESS_READY;
    t->p.context[9]=arg;t->p.context[10]=i;
    t->p.context[15]=entry;t->p.context[16]=0x23;t->p.context[17]=0x202;
    t->p.context[18]=0x40000000ULL+(7+2*i)*USER_PAGE;t->p.context[19]=0x1b;
    fx_init(t);t->prepared=1;
}
/* Called with scheduler lock held. A wake racing the blocking syscall is
 * recorded, but only the original CPU can publish the saved context. */
static void wake_task(unsigned i,uint64_t result){
    struct task *t=&tasks[i];
    t->woken=1;t->wait_result=result;wake_count++;
    if(t->p.state==PROCESS_BLOCKED&&!load(&t->owned)){
        t->p.context[14]=result;t->wait_kind=WAIT_NONE;t->woken=0;
        t->p.state=PROCESS_READY;enqueue(t->last,i);
    }
}
static void finish_thread(unsigned i){
    struct task *t=&tasks[i];
    if(t->wait_kind==WAIT_JOIN&&!t->woken)tasks[t->wait_target].joiner=NO_SLOT;
    t->wait_kind=WAIT_NONE;
    for(unsigned m=0;m<8;m++)if(mutex_addr[m]&&mutex_owner[m]==i)mutex_release(m);
    if(t->joiner<TASKS){
        unsigned j=t->joiner;t->joined=1;joined_count++;
        wake_task(j,t->p.status);
    }
    live_count--;
}
static int replace_image(struct task *t,unsigned image,uint64_t arg){
    struct process replacement={0};
    const struct elf_image *e=image==2?&path_image[index_of(t)]:&catalog[image];
    struct elf_image linked;
    if(e->dynamic){linked=*e;if(!elf_link(&linked,libraries))return 0;e=&linked;}
    if(!process_prepare_image(&replacement,e))return 0;
    if(!paging_mp_space(&replacement.space)){(void)process_release(&replacement);return 0;}
    replacement.pid=t->pid;replacement.preemptions=t->p.preemptions;
    replacement.context[9]=arg;replacement.context[15]=replacement.entry;replacement.context[16]=0x23;
    replacement.context[17]=0x202;replacement.context[18]=paging_stack_top(&replacement.space);replacement.context[19]=0x1b;
    t->p.state=PROCESS_READY;
    if(!process_release(&t->p))user_test_fault();
    t->p=replacement;t->tls=0;t->startup=t->pending_startup;remember_modules(t,e);
    for(unsigned i=0;i<sizeof t->fx;i++)t->fx[i]=0;
    fx_init(t);return 1;
}
/* Called only with the scheduler lock held, after kernel CR3 restored.
 * Release physical resources before publishing zombie status or reaping. */
static void finish_process(unsigned i){
    struct task *t=&tasks[i];
    unsigned pid=t->pid,parent=t->parent;
    uint64_t status=t->p.status,vector=t->p.fault_vector;
    enum process_state state=t->p.state;
    for(unsigned j=0;j<t->output_len&&proc_output_len<sizeof proc_output;j++)
        proc_output[proc_output_len++]=t->output[j];
    t->output_len=0;
    ap_vfs_finish(&t->files);
    if(!process_release(&t->p))user_test_fault();
    t->p.pid=pid;t->p.status=status;t->p.fault_vector=vector;t->p.state=state;
    t->wait_kind=WAIT_NONE;live_count--;
    for(unsigned j=1;j<TASKS;j++)if(tasks[j].live&&!tasks[j].joined&&tasks[j].parent==pid){
        tasks[j].parent=0;orphans++;
        if(terminal(&tasks[j])){if(tasks[j].p.status)orphan_failures++;reap_process(j);}
    }
    if(!i){root_status=(unsigned)status;return;}
    if(!parent){if(status)orphan_failures++;reap_process(i);return;}
    for(unsigned j=0;j<TASKS;j++){
        struct task *q=&tasks[j];
        if(q->live&&!q->joined&&q->pid==parent&&!terminal(q)){
            if(q->wait_kind==WAIT_PROCESS&&!q->woken&&(!q->wait_addr||q->wait_addr==pid)){
                wake_task(j,wait_value(t));reap_process(i);
            }
            return;
        }
    }
    t->parent=0;orphans++;if(status)orphan_failures++;reap_process(i);
}
int mp_step(unsigned cpu){
    if(!load(&active)||cpu>participants)return 0;
    if(!ready_for(cpu)){
        __atomic_fetch_add(&perf[cpu].skips,1,__ATOMIC_RELAXED);return 0;
    }
    unsigned stolen=0,n=take(cpu,&stolen);
    if(n==ISOLATED_MAX)return 0;
    struct task *t=&tasks[n];struct local *l=&local[cpu];
    lock();
    if(!load(&active)||load(&cancel)){store(&t->owned,0);unlock();return 0;}
    if(!load(&t->owned)||!(t->affinity&(1u<<cpu)))user_test_fault();
    steals+=stolen;
    __atomic_fetch_add(&perf[cpu].dispatches,1,__ATOMIC_RELAXED);
    if(t->migration_pending&&t->last==cpu)user_test_fault();
    if(t->dispatches&&t->last!=cpu){t->migrations++;moves++;}
    t->migration_pending=0;t->last=cpu;t->dispatches++;
    if(managed()&&(t->cancel_requested||t->terminate_signal||t->dispatches>LIFE_DISPATCHES)){
        t->p.state=PROCESS_FAULTED;t->p.status=t->terminate_signal?128+t->terminate_signal:t->cancel_requested?125:124;
        store(&t->owned,0);done++;if(proc_batch)finish_process(n);else finish_thread(n);unlock();return 1;
    }
    /* Publish process state under the lock for waitpid/signal readers.
     * The older isolated ELF path can still prepare in parallel. */
    if(proc_batch&&!t->prepared&&!prepare(t,n)){
        t->p.status=12;t->p.state=PROCESS_FAULTED;store(&t->owned,0);
        done++;finish_process(n);unlock();return 1;
    }
    unlock();
    /* Each worker independently constructs its ELF address space. */
    if(!t->prepared&&!prepare(t,n)){
        lock();t->p.status=12;t->p.state=PROCESS_FAULTED;
        store(&t->owned,0);done++;if(proc_batch)finish_process(n);unlock();return 1;
    }
    if(t->p.state!=PROCESS_READY)user_test_fault();
    lock();t->p.state=PROCESS_RUNNING;
    l->current=t;running++;if(running>peak)peak=running;unlock();
    if(thread_batch?!paging_thread_enter(task_space(t)):!paging_space_enter(task_space(t)))user_test_fault();
    fx_restore(t);fs_base(t->tls);
    aw(0x3e0,3);aw(0x320,0x52);aw(0x380,200000);
    uint64_t result=mp_resume(t->p.context,&l->saved);
    aw(0x320,0x10052);aw(0x380,0);
    fx_save(t);fs_base(0);
    if(thread_batch?!paging_thread_leave(task_space(t)):!paging_user_leave(task_space(t)))user_test_fault();
    l->saved=0;l->current=0;
    __asm__ volatile("sti; nop; cli":::"memory");
    lock();running--;
    if(entry_stacks[cpu-1].usable[0]!=CANARY)user_test_fault();
    if(managed()&&(t->cancel_requested||t->terminate_signal))result=5;
    if(result==6&&proc_batch){
        if(replace_image(t,t->image,t->argument))execs++;
        else t->p.context[14]=(uint64_t)-12;
        result=4;
    }
    if(result==8&&proc_batch){
        t->p.context[14]=(uint64_t)-11;
        if(spawned<LIFE_CREATES&&next_pid<0x7fffffffu){
            for(unsigned i=1;i<TASKS;i++)if(!tasks[i].live||tasks[i].joined){
                struct task *q=&tasks[i];*q=(struct task){0};
                if(!process_clone(&q->p,&t->p)){t->p.context[14]=(uint64_t)-12;break;}
                if(!ap_vfs_inherit(&q->files,&t->files))user_test_fault();
                q->live=1;q->prepared=1;q->pid=next_pid++;q->parent=t->pid;q->p.pid=q->pid;
                q->startup=t->startup;q->argument=t->argument;q->image=t->image;
                q->module_mask=t->module_mask;q->randomized=t->randomized;
                for(unsigned j=0;j<ELF_MODULES;j++)q->modules[j]=t->modules[j];
                for(unsigned j=0;j<20;j++)q->p.context[j]=t->p.context[j];
                q->p.context[14]=0;q->tls=t->tls;
                for(unsigned j=0;j<sizeof q->fx;j++)q->fx[j]=t->fx[j];
                q->affinity=(1u<<(participants+1))-2;
                live_count++;spawned++;enqueue(cpu,i);t->p.context[14]=q->pid;break;
            }
        }
        result=4;
    }
    if(result==7&&proc_batch){
        struct elf_image *plan=&runtime_plan[n];
        if(process_map_libraries(&t->p,plan,1)){
            remember_modules(t,plan);t->p.context[14]=t->pending_library+1;
        }else t->p.context[14]=(uint64_t)-12;
        result=4;
    }
    if(result==3&&managed()){
        t->p.state=PROCESS_BLOCKED;
        store(&t->owned,0);
        if(t->woken){
            t->p.context[14]=t->wait_result;t->wait_kind=WAIT_NONE;t->woken=0;
            t->p.state=PROCESS_READY;enqueue(cpu,n);
        }
    }else if((result==4||(result==2&&t->p.preemptions<MAX_SLICES))&&!load(&cancel)){
        t->p.state=PROCESS_READY;
        unsigned dest=cpu;
        if(t->p.preemptions==1){dest=migrate(cpu,t);t->migration_pending=dest!=cpu;}
        store(&t->owned,0);enqueue(dest,n);
    }else{
        if(result==0)t->p.state=PROCESS_EXITED;
        else{t->p.state=PROCESS_FAULTED;if(result==2)t->p.status=124;if(result==5)t->p.status=125;}
        if(managed()&&result==1)t->p.status=128+t->p.fault_vector;
        if(proc_batch&&result==5)t->p.status=128+t->terminate_signal;
        store(&t->owned,0);done++;
        if(proc_batch)finish_process(n);else if(lifecycle())finish_thread(n);
    }
    unlock();return 1;
}
static int run_batch(const struct elf_image *image,unsigned generic,uint64_t arg,unsigned threads,const struct ghost_startup *launch,unsigned wide){
    unsigned online=smp_online_count();
    if(online<2||!smp_ready())return -19;
    if(load(&active)||load(&failed))return -16;
    lapic=acpi_local_apic();if(!lapic)return -19;
    participants=online-1;
    if(!wide&&participants>3)participants=3;
    unsigned batch_tasks=wide?ISOLATED_MAX:TASKS;
    if(wide&&(!generic||threads||launch))return -22;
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
    generic_batch=generic;batch_arg=arg;proc_batch=threads==3;thread_batch=proc_batch?0:threads;
    for(unsigned i=0;i<batch_tasks;i++){
        struct task *t=&tasks[i];
        *t=(struct task){0};
        t->affinity=wide?(1u<<(1+i%participants)):generic?mask:i==0?2u:i==1?(participants>=2?4u:2u):mask;
        t->mode=i==2?1:i==3?2:0;
    }
    if(thread_batch){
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
    if(managed()){
        live_count=1;created_count=joined_count=blocked_count=wake_count=0;
        for(unsigned i=0;i<8;i++){mutex_addr[i]=0;mutex_owner[i]=NO_SLOT;}
        for(unsigned i=0;i<TASKS;i++){
            tasks[i].live=i==0;tasks[i].joiner=NO_SLOT;tasks[i].generation=1;
        }
    }
    if(proc_batch){
        catalog[0]=batch_image;
        spawned=execs=reaped=orphans=signals=root_status=orphan_failures=proc_output_len=0;
        if(next_pid>=0x7fffffffu){unlock();return -11;}
        if(!ap_vfs_begin()){unlock();return -16;}
        cache_before=paging_cache_stat(2);
        tasks[0].files.uid=1000;
        tasks[0].pid=next_pid++;tasks[0].argument=arg;
        if(launch)tasks[0].startup=*launch;
        tasks[0].startup.argument=arg;
    }
    for(unsigned i=1;i<=participants;i++){
        struct runqueue *q=&queues[i];rq_lock(q);
        if(q->length)user_test_fault();
        __atomic_store_n(&q->eligible,0,__ATOMIC_SEQ_CST);rq_unlock(q);
    }
    if(wide){for(unsigned i=0;i<batch_tasks;i++)enqueue(1+i%participants,i);}
    else {enqueue(1,0);if(!managed()){enqueue(participants>=2?2:1,1);enqueue(1,2);enqueue(1,3);}}
    store(&active,1);unlock();
    for(unsigned i=1;i<=participants;i++)if(!smp_wake(i)){store(&cancel,1);store(&failed,1);return -5;}
    unsigned bound=LIMIT;
    for(;;){
        lock();unsigned n=done;
        if(managed()){
            if(!live_count){unlock();break;}
            unsigned queued=0;
            for(unsigned i=1;i<=participants;i++)queued+=rq_length(i);
            /* With no running/ready tasks, no future producer can wake a
             * blocked group. Reap every waiter with deadlock status. */
            unsigned owned=0;for(unsigned i=0;i<TASKS;i++)owned+=load(&tasks[i].owned)!=0;
            if(!queued&&!running&&!owned){
                if(proc_batch){store(&failed,1);store(&cancel,1);unlock();return -5;}
                for(unsigned i=0;i<TASKS;i++)if(tasks[i].live&&!terminal(&tasks[i])){
                    tasks[i].p.status=35;tasks[i].p.state=PROCESS_FAULTED;tasks[i].wait_kind=WAIT_NONE;
                }
                live_count=0;unlock();break;
            }
        }
        unlock();
        if(!managed()&&n==batch_tasks)break;
        if(!--bound){store(&cancel,1);store(&failed,1);return -5;}
        __asm__ volatile("pause");
    }
    lock();store(&active,0);unlock();
    if(proc_batch){
        if(proc_output_len)console_text(proc_output,proc_output_len);
        serial("Process root status: ");console_number(root_status);serial("\r\n");
        last_peak=peak;last_steals=steals;last_moves=moves;
        last_spawned=spawned;last_execs=execs;last_reaped=reaped;last_orphans=orphans;last_signals=signals;
        last_cache_hits=paging_cache_stat(2)-cache_before;
        unsigned ok=paging_named_end()&&ap_vfs_end()&&!root_status&&!orphan_failures&&spawned==reaped&&physical_available()==before&&
                    !paging_cache_stat(0)&&!paging_cache_stat(1)&&!paging_ref_stat()&&memory_audit();
        if(ok)proc_runs++;
        mp_status();return ok?0:-5;
    }
    unsigned ok=generic||peak>=(participants>=2?2u:1u),used_cpus=0;
    for(unsigned i=0;i<batch_tasks;i++){
        struct task *t=&tasks[i];const uint64_t *d=(const uint64_t *)t->p.data;
        if(lifecycle()&&!t->live)continue;
        if(t->last<CPUS)used_cpus|=1u<<t->last;
        if(__atomic_exchange_n(&t->owned,1,__ATOMIC_ACQUIRE))user_test_fault();
        if(!t->prepared||!t->dispatches||!(t->affinity&(1u<<t->last)))ok=0;
        else if(wide){if(t->p.state!=PROCESS_EXITED||t->p.status||t->p.preemptions<3||!d||d[0]!=t->p.pid||!d[1]||d[2]!=t->last||t->migrations)ok=0;}
        else if(generic){if(lifecycle()&&i&&t->joined){if(!terminal(t))ok=0;}else if(t->p.state!=PROCESS_EXITED||t->p.status)ok=0;}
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
    if(physical_available()!=before||!memory_audit())ok=0;
    last_peak=peak;last_steals=steals;last_moves=moves;
    if(lifecycle()){
        last_created=created_count;last_joined=joined_count;last_blocked=blocked_count;last_wakes=wake_count;
        if(ok)life_runs++;
    }else if(ok){if(threads)thread_runs++;else if(generic)elf_runs++;else completed_runs++;}
    if(wide){
        if(used_cpus!=mask)ok=0;
        if(ok)scale_runs++;
        serial("MP scale tasks: ");console_number(batch_tasks);
        serial(" CPU mask: ");console_number(used_cpus);
        serial(" peak: ");console_number(peak);
        serial(ok?" PASS\r\n":" FAIL\r\n");
    }
    mp_status();return ok?0:-5;
}
int mp_run(void){
    static const uint8_t data[32]={0};
    struct elf_image e={.code=mp_program_start,.data=data,.code_size=(uintptr_t)mp_program_end-(uintptr_t)mp_program_start,.data_size=sizeof data,.entry=USER_CODE,.data_mem_size=sizeof data};
    return run_batch(&e,0,0,0,0,0);
}
int mp_run_scale(void){
    static const uint8_t data[32]={0};
    struct elf_image e={.code=mp_program_start,.data=data,.code_size=(uintptr_t)mp_program_end-(uintptr_t)mp_program_start,.data_size=sizeof data,.entry=USER_CODE,.data_mem_size=sizeof data};
    return run_batch(&e,1,0,0,0,1);
}
int mp_run_elf(const uint8_t *image,unsigned size,uint64_t arg){
    struct elf_image e;
    if(!elf_validate(image,size,&e)||e.dynamic)return -8;
    return run_batch(&e,1,arg,0,0,0);
}
int mp_run_threads(const uint8_t *image,unsigned size,uint64_t arg){
    struct elf_image e;
    if(!elf_validate(image,size,&e)||e.extended)return -8;
    return run_batch(&e,1,arg,1,0,0);
}
int mp_run_lifecycle(const uint8_t *image,unsigned size,uint64_t arg){
    struct elf_image e;
    if(!elf_validate(image,size,&e)||e.extended||!e.data||e.data_mem_size>0xe00)return -8;
    return run_batch(&e,1,arg,2,0,0);
}
static int run_processes(const uint8_t *image,unsigned size,uint64_t arg,const struct ghost_startup *launch){
    struct elf_image e,child;
    if(!mp_idle())return -16;
    if(!elf_validate(image,size,&e))return -8;
    const char *names[]={"/tmp/libghost.so","/tmp/libextra.so"};
    for(unsigned i=0;i<ELF_MODULES;i++){
        int lib=vfs_kread(names[i],library_file[i],sizeof library_file[i]);
        libraries[i]=(struct elf_source){library_file[i],lib>0?(unsigned)lib:0};
    }
    if(e.dynamic&&!elf_link(&e,libraries))return -8;
    int n=vfs_kread("/bin/hello",catalog_file,sizeof catalog_file);
    if(n<0||!elf_validate(catalog_file,(unsigned)n,&child)||child.extended)return -8;
    for(unsigned i=0;i<child.code_size;i++)catalog_code[i]=child.code[i];
    for(unsigned i=0;i<child.data_size;i++)catalog_data[i]=child.data[i];
    child.code=catalog_code;child.data=catalog_data;catalog[1]=child;
    return run_batch(&e,1,arg,3,launch,0);
}
int mp_run_processes(const uint8_t *image,unsigned size,uint64_t arg){return run_processes(image,size,arg,0);}
int mp_run_sdk(const uint8_t *image,unsigned size,const struct ghost_startup *launch){
    if(!startup_valid(launch))return -22;
    return run_processes(image,size,launch->argument,launch);
}
void mp_status(void){
    serial("MP batches: ");console_number(completed_runs);
    serial("\r\nMP concurrent contexts: ");console_number(last_peak);
    serial("\r\nMP migrations: ");console_number(last_moves);
    serial("\r\nMP stolen tasks: ");console_number(last_steals);serial("\r\n");
    serial("MP ELF batches: ");console_number(elf_runs);serial("\r\nMP thread batches: ");console_number(thread_runs);serial("\r\nMP shared root peak: ");console_number(last_thread_peak);serial("\r\nMP lifecycle batches: ");console_number(life_runs);
    serial("\r\nThreads created: ");console_number(last_created);
    serial("\r\nThreads joined: ");console_number(last_joined);
    serial("\r\nThread blocks: ");console_number(last_blocked);
    serial("\r\nThread wakes: ");console_number(last_wakes);
    serial("\r\nMP process batches: ");console_number(proc_runs);
    serial("\r\nProcesses spawned: ");console_number(last_spawned);
    serial("\r\nProcesses exec: ");console_number(last_execs);
    serial("\r\nProcesses reaped: ");console_number(last_reaped);
    serial("\r\nProcesses orphaned: ");console_number(last_orphans);
    serial("\r\nProcess signals: ");console_number(last_signals);
    serial("\r\nRX cache hits: ");console_number(last_cache_hits);
    serial("\r\nRX cache frames: ");console_number(paging_cache_stat(0));
    serial("\r\nRX cache references: ");console_number(paging_cache_stat(1));
    serial("\r\nMP AP userspace (restricted ABI)\r\n");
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

/* Enter with IF clear. A producer publishes ready before checking
 * sleeping; the consumer publishes sleeping before rechecking ready.
 * An IPI arriving before HLT stays pending until STI;HLT. */
void mp_idle_wait(unsigned cpu){
    __atomic_store_n(&sleeping[cpu],1,__ATOMIC_SEQ_CST);
    if(!load(&active)||load(&cancel)||cpu>participants||
       !ready_for(cpu)){
        __atomic_fetch_add(&perf[cpu].halts,1,__ATOMIC_RELAXED);
        __asm__ volatile("sti; hlt; cli":::"memory");
    }
    __atomic_store_n(&sleeping[cpu],0,__ATOMIC_SEQ_CST);
}
void mp_perf_status(void){
    for(unsigned i=1;i<smp_online_count();i++){
        serial("CPU ");console_number(i);serial(" scheduler dispatches ");
        console_number(__atomic_load_n(&perf[i].dispatches,__ATOMIC_RELAXED));
        serial(" empty-lock skips ");console_number(__atomic_load_n(&perf[i].skips,__ATOMIC_RELAXED));
        serial(" idle halts ");console_number(__atomic_load_n(&perf[i].halts,__ATOMIC_RELAXED));
        serial(" frame-cache hits ");console_number(physical_cache_stat(i,1));
        serial(" misses ");console_number(physical_cache_stat(i,2));serial("\r\n");
        serial("CPU ");console_number(i);serial(" table reserve/free/hits/misses ");
        for(unsigned j=0;j<4;j++){
            if(j)serial("/");
            console_number(physical_table_stat(i,j==1?3:j==2?1:j==3?2:0));
        }
        serial("\r\n");
    }
}
int mp_idle(void){return !load(&active)&&!load(&failed);}
