#include "ipc.h"
#include "process.h"
#include "memory.h"
#include "user.h"

#define CAPACITY 2
enum wait_kind { SEND, RECEIVE, LOCK, SEM, WAIT_COUNT };
struct waiter {struct process *p;uint64_t value;};
struct waitq {struct waiter entries[PROCESS_MAX];unsigned count;};
static struct {
    uintptr_t frame;
    unsigned members,head,count,sem,abandoned;
    uint32_t messages[CAPACITY];
    struct process *owner;
    struct waitq waits[WAIT_COUNT];
} group;

static void check_irq(void) {
    uint64_t flags;__asm__ volatile("pushfq; pop %0":"=r"(flags));
    if(flags&(1u<<9))user_test_fault();
}
uintptr_t ipc_frame(void){return group.frame;}
int ipc_open(void) {
    check_irq();
    if(group.frame)return 0;
    group.frame=physical_alloc();
    return group.frame!=0;
}
int ipc_join(struct process *p) {
    check_irq();
    if(!group.frame||!p||p->ipc_member||p->state!=PROCESS_READY||p->context_ready||
       !paging_space_shared(&p->space,group.frame))return 0;
    p->ipc_member=1;group.members++;return 1;
}
int ipc_close(void) {
    check_irq();
    if(!group.frame||group.members||group.owner)return 0;
    for(unsigned i=0;i<WAIT_COUNT;i++)if(group.waits[i].count)return 0;
    for(unsigned i=0;i<4096;i++)((volatile uint8_t *)group.frame)[i]=0;
    if(!physical_free(group.frame))return 0;
    group=(__typeof__(group)){0};
    return 1;
}
static struct waiter take(enum wait_kind kind) {
    struct waitq *q=&group.waits[kind];
    if(!q->count)return (struct waiter){0};
    struct waiter w=q->entries[0];
    for(unsigned i=1;i<q->count;i++)q->entries[i-1]=q->entries[i];
    q->entries[--q->count]=(struct waiter){0};
    return w;
}
static void wake(struct process *p,uint64_t result) {
    if(!p||p->state!=PROCESS_BLOCKED||!p->ipc_member||!p->context_ready)user_test_fault();
    p->context[14]=result;p->state=PROCESS_READY;p->ipc_wakes++;
}
static int block(struct process *p,enum wait_kind kind,uint64_t value) {
    struct waitq *q=&group.waits[kind];
    if(q->count>=PROCESS_MAX||p->state!=PROCESS_RUNNING||!p->context_ready)user_test_fault();
    q->entries[q->count++]=(struct waiter){p,value};
    p->state=PROCESS_BLOCKED;p->ipc_blocks++;
    return 1;
}
static void push(uint32_t v) {
    if(group.count>=CAPACITY)user_test_fault();
    group.messages[(group.head+group.count)%CAPACITY]=v;group.count++;
}
static uint32_t pop(void) {
    if(!group.count)user_test_fault();
    uint32_t v=group.messages[group.head];group.messages[group.head]=0;
    group.head=(group.head+1)%CAPACITY;group.count--;return v;
}
static void unlock(unsigned abandoned) {
    struct waiter w=take(LOCK);
    group.owner=w.p;
    if(w.p){group.abandoned=0;wake(w.p,abandoned?(uint64_t)-130:0);}
    else group.abandoned=abandoned;
}
void ipc_finish(struct process *p) {
    check_irq();
    if(!p->ipc_member)return;
    if(p->state!=PROCESS_EXITED&&p->state!=PROCESS_FAULTED)user_test_fault();
    if(group.owner==p)unlock(1);
    for(unsigned k=0;k<WAIT_COUNT;k++)
        for(unsigned i=0;i<group.waits[k].count;i++)
            if(group.waits[k].entries[i].p==p)user_test_fault();
    if(!group.members||!paging_space_shared(&p->space,0))user_test_fault();
    group.members--;p->ipc_member=0;
}
int ipc_call(struct process *p,uint64_t number,uint64_t arg,uint64_t *result) {
    check_irq();
    *result=0;
    if(!group.frame||!p->ipc_member){*result=(uint64_t)-13;return 0;}
    struct waiter w;
    switch(number){
        case 6: /* send unsigned 32-bit word */
            if(arg>UINT32_MAX){*result=(uint64_t)-22;return 0;}
            w=take(RECEIVE);
            if(w.p)wake(w.p,arg);
            else if(group.count==CAPACITY)return block(p,SEND,arg);
            else push((uint32_t)arg);
            return 0;
        case 7: /* receive */
            if(!group.count)return block(p,RECEIVE,0);
            *result=pop();
            w=take(SEND);
            if(w.p){push((uint32_t)w.value);wake(w.p,0);}
            return 0;
        case 8: /* mutex acquire */
            if(group.owner==p){*result=(uint64_t)-35;return 0;}
            if(group.owner)return block(p,LOCK,0);
            group.owner=p;
            if(group.abandoned){group.abandoned=0;*result=(uint64_t)-130;}
            return 0;
        case 9: /* mutex release */
            if(group.owner!=p){*result=(uint64_t)-1;return 0;}
            unlock(0);return 0;
        case 10: /* semaphore wait */
            if(!group.sem)return block(p,SEM,0);
            group.sem--;return 0;
        case 11: /* semaphore post */
            w=take(SEM);
            if(w.p)wake(w.p,0);
            else if(group.sem==CAPACITY)*result=(uint64_t)-75;
            else group.sem++;
            return 0;
        default:*result=(uint64_t)-38;return 0;
    }
}
