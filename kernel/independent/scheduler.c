#include "scheduler.h"
#include "timer.h"
#include "paging.h"

#define WORKERS 4u
#define SLOTS (WORKERS+1)
#define STACK_SIZE 16384u
#define CANARY 0x47484f535453544bULL
enum state { EMPTY, READY, RUNNING, ZOMBIE };
struct thread {
    uintptr_t sp;
    thread_fn entry;
    void *arg;
    unsigned id;
    enum state state;
};
static struct thread threads[SLOTS];
static struct {uint8_t guard[4096];uint64_t usable[STACK_SIZE/8];} stacks[WORKERS] __attribute__((aligned(4096)));
int scheduler_guards(void){
    for(unsigned i=0;i<sizeof stacks/sizeof stacks[0];i++)
        if(!paging_kernel_guard((uintptr_t)stacks[i].guard))return 0;
    return 1;
}
static unsigned current,next_id,ready_mask;
static unsigned preempt_active;
static volatile uint64_t preemptions[SLOTS];
extern void context_switch(uintptr_t *old_sp,uintptr_t new_sp);
extern int context_probe(void);

static void require_irq_off(void) {
    uintptr_t flags;
    __asm__ volatile("pushfq; pop %0":"=r"(flags)::"memory");
    if(flags&(1u<<9))scheduler_fault();
}
static uintptr_t bottom(unsigned slot) {return (uintptr_t)stacks[slot-1].usable;}
static uintptr_t top(unsigned slot) {return bottom(slot)+STACK_SIZE;}
static int stack_ok(unsigned slot) {
    return !slot||stacks[slot-1].usable[0]==CANARY;
}
static void scrub(unsigned slot) {
    for(unsigned i=0;i<STACK_SIZE/sizeof(uint64_t);i++)
        stacks[slot-1].usable[i]=0;
}
static int saved_ok(unsigned slot) {
    uintptr_t sp=threads[slot].sp;
    if(!slot)return sp!=0;
    return stack_ok(slot)&&sp>=bottom(slot)+sizeof(uint64_t)&&
        sp<=top(slot)-7*sizeof(uint64_t)&&!(sp&7);
}
static void schedule(int from_irq) {
    require_irq_off();
    unsigned old=current;
    if(!stack_ok(old))scheduler_fault();
    if(old){
        uintptr_t sp;
        __asm__ volatile("mov %%rsp,%0":"=r"(sp));
        if(sp<bottom(old)+sizeof(uint64_t)||sp>=top(old))scheduler_fault();
    }
    if(threads[old].state==RUNNING){threads[old].state=READY;ready_mask|=1u<<old;}
    else if(threads[old].state!=ZOMBIE)scheduler_fault();
    if(!ready_mask||(ready_mask>>SLOTS))scheduler_fault();
    unsigned after=ready_mask&~((1u<<(old+1))-1u);
    unsigned next=(unsigned)__builtin_ctz(after?after:ready_mask);
    if(threads[next].state!=READY)scheduler_fault();
    ready_mask&=~(1u<<next);
    threads[next].state=RUNNING;
    current=next;
    if(next!=old){
        if(!saved_ok(next))scheduler_fault();
        if(from_irq)preemptions[old]++;
        context_switch(&threads[old].sp,threads[next].sp);
    }
    if(current!=old||threads[old].state!=RUNNING||!stack_ok(old))scheduler_fault();
}
static _Noreturn void thread_boot(void) {
    require_irq_off();
    if(!current||threads[current].state!=RUNNING||!threads[current].entry)scheduler_fault();
    if(preempt_active)__asm__ volatile("sti":::"memory");
    threads[current].entry(threads[current].arg);
    thread_exit();
}
void scheduler_init(void) {
    require_irq_off();
    /* One initialization per boot; no live contexts to discard. */
    if(next_id)scheduler_fault();
    threads[0].state=RUNNING;
    current=0;
    next_id=1;
}
unsigned thread_create(thread_fn entry,void *arg) {
    require_irq_off();
    if(!entry||!next_id||next_id==UINT32_MAX)return 0;
    for(unsigned i=1;i<SLOTS;i++){
        if(threads[i].state!=EMPTY)continue;
        scrub(i);stacks[i-1].usable[0]=CANARY;
        uint64_t *frame=(uint64_t *)top(i)-8;
        /* Six callee-saved registers, return RIP, then zero sentinel.
         * RET enters C with RSP mod 16 == 8 as required by SysV. */
        frame[6]=(uintptr_t)thread_boot;
        threads[i]=(struct thread){(uintptr_t)frame,entry,arg,next_id++,READY};
        ready_mask|=1u<<i;
        return threads[i].id;
    }
    return 0;
}
void thread_yield(void) {
    uintptr_t flags;
    __asm__ volatile("pushfq; pop %0; cli":"=r"(flags)::"memory");
    schedule(0);
    if(flags&(1u<<9))__asm__ volatile("sti":::"memory");
}
void scheduler_tick(void) {
    if(preempt_active)schedule(1);
}
_Noreturn void thread_exit(void) {
    __asm__ volatile("cli":::"memory");
    if(!current||threads[current].state!=RUNNING)scheduler_fault();
    threads[current].state=ZOMBIE;
    schedule(0);
    scheduler_fault();
}
int thread_done(unsigned id) {
    require_irq_off();
    if(!id)return 0;
    for(unsigned i=1;i<SLOTS;i++)
        if(threads[i].id==id)return threads[i].state==ZOMBIE;
    return 0;
}
int thread_reap(unsigned id) {
    require_irq_off();
    if(current||!id)return 0;
    for(unsigned i=1;i<SLOTS;i++)
        if(threads[i].id==id&&threads[i].state==ZOMBIE){
            if(!stack_ok(i))scheduler_fault();
            scrub(i);threads[i]=(struct thread){0};
            return 1;
        }
    return 0;
}

/* Deterministic test: every worker must run once per round, keep its own
 * local state and preserve the six ABI callee-saved registers. */
static unsigned trace[WORKERS*3],length,failed,finished;
static uintptr_t local_addresses[WORKERS];
static void worker(void *arg) {
    unsigned n=(unsigned)(uintptr_t)arg;
    volatile uint64_t local=0x1234567800000000ULL+n;
    local_addresses[n]=(uintptr_t)&local;
    for(unsigned round=0;round<3;round++){
        if(length>=WORKERS*3){failed=1;return;}
        trace[length++]=n;
        if(!context_probe()||local!=0x1234567800000000ULL+n+round)failed=1;
        local++;
    }
    finished++;
    if(n==0)thread_exit(); /* Explicit exit and implicit return both tested. */
}
static void reused_worker(void *arg) {
    unsigned *value=arg;
    *value=42;
}
int scheduler_test(void) {
    scheduler_init();
    thread_yield(); /* Only bootstrap is runnable. */
    unsigned ids[WORKERS];
    if(thread_create(0,0)||thread_reap(0)||thread_done(0))return 0;
    for(unsigned i=0;i<WORKERS;i++){
        ids[i]=thread_create(worker,(void *)(uintptr_t)i);
        if(!ids[i]||thread_done(ids[i])||thread_reap(ids[i]))return 0;
    }
    if(thread_create(worker,0))return 0;
    for(unsigned round=0;round<3;round++){
        thread_yield();
        if(length!=(round+1)*WORKERS||finished||failed)return 0;
        for(unsigned j=0;j<length;j++)if(trace[j]!=j%WORKERS)return 0;
    }
    thread_yield();
    if(finished!=WORKERS||failed)return 0;
    for(unsigned i=0;i<WORKERS;i++){
        uintptr_t a=local_addresses[i];
        if(a<=bottom(i+1)||a>=top(i+1)||!thread_done(ids[i])||
           !thread_reap(ids[i])||thread_done(ids[i])||thread_reap(ids[i]))return 0;
    }
    unsigned value=0,id=thread_create(reused_worker,&value);
    if(!id||id==ids[0]||thread_reap(ids[0]))return 0;
    thread_yield();
    if(value!=42||!thread_done(id)||!thread_reap(id))return 0;
    thread_yield();
    return current==0&&threads[0].state==RUNNING;
}

/* Two non-yielding assembly probes rendezvous with bootstrap. The gate
 * cannot open until IRQ0 has suspended both workers. */
volatile uint8_t preempt_ready[2],preempt_gate;
static volatile unsigned probe_result[2];
extern int preempt_probe_a(void);
extern int preempt_probe_b(void);
static void preempt_worker(void *arg) {
    unsigned n=(unsigned)(uintptr_t)arg;
    probe_result[n]=(unsigned)(n?preempt_probe_b():preempt_probe_a());
}
int preemption_test(void) {
    require_irq_off();
    if(current||preempt_active)return 0;
    unsigned a=thread_create(preempt_worker,0);
    unsigned b=thread_create(preempt_worker,(void *)1);
    if(!a||!b)return 0;
    uint64_t start=timer_ticks;
    preempt_active=1;
    if(!timer_schedule_enable())scheduler_fault();
    while(!preempt_ready[0]||!preempt_ready[1]||!preemptions[1]||!preemptions[2]){
        if(timer_ticks-start>200)scheduler_fault();
        __asm__ volatile("sti; hlt; cli":::"memory");
    }
    preempt_gate=1;
    while(!thread_done(a)||!thread_done(b)){
        if(timer_ticks-start>200)scheduler_fault();
        __asm__ volatile("sti; hlt; cli":::"memory");
    }
    if(!timer_schedule_disable())scheduler_fault();
    preempt_active=0;
    return probe_result[0]==1&&probe_result[1]==1&&preemptions[0]>0&&
        preemptions[1]>0&&preemptions[2]>0&&thread_reap(a)&&thread_reap(b)&&
        current==0&&threads[0].state==RUNNING;
}
