#include "user.h"
#include "mp_sched.h"
#include "process.h"
#include "paging.h"
#include "memory.h"
#include "timer.h"
#include "ipc.h"
#include "vfs.h"
#include "console.h"
#include "gui.h"
#include "net.h"
#include <stddef.h>

/* 64-bit TSS: no I/O bitmap present (offset beyond descriptor limit). */
struct __attribute__((packed)) tss64 {
    uint32_t reserved0;
    uint64_t rsp0,rsp1,rsp2,reserved1,ist[7],reserved2;
    uint16_t reserved3,iomap;
};
_Static_assert(sizeof(struct tss64)==104,"TSS layout");
struct __attribute__((packed)) descriptor_ptr {uint16_t limit;uint64_t base;};
static struct tss64 tss;
static uint64_t gdt[7] __attribute__((aligned(16)));
static struct {uint8_t guard[4096],usable[16384];} entry_bank __attribute__((aligned(4096)));
#define entry_stack entry_bank.usable
int user_guards(void){return paging_kernel_guard((uintptr_t)entry_bank.guard);}
static struct process *active;
static unsigned scheduled;
extern uint64_t user_resume(const uint64_t *frame);
extern const uint8_t user_program_start[],user_program_end[];
extern uint64_t user_enter(uintptr_t rip,uintptr_t rsp,uint64_t mode);

extern uintptr_t kernel_emergency_top(unsigned,unsigned);
int user_tss_init(void) {
    tss.rsp0=(uintptr_t)entry_stack+sizeof entry_stack;
    tss.iomap=sizeof tss;for(unsigned i=0;i<3;i++)tss.ist[i]=kernel_emergency_top(0,i+1);
    gdt[1]=0x00af9b000000ffffULL; /* accessed kernel code */
    gdt[2]=0x00cf93000000ffffULL;
    gdt[3]=0x00cff3000000ffffULL; /* Ring 3 data */
    gdt[4]=0x00affb000000ffffULL; /* Ring 3 code */
    uintptr_t base=(uintptr_t)&tss;
    uint64_t limit=sizeof tss-1;
    gdt[5]=limit|((base&0xffffffULL)<<16)|(0x89ULL<<40)|((base&0xff000000ULL)<<32);
    gdt[6]=base>>32;
    struct descriptor_ptr ptr={sizeof gdt-1,(uintptr_t)gdt};
    __asm__ volatile("lgdt %0; ltr %%ax"::"m"(ptr),"a"((uint16_t)0x28):"memory");
    uint16_t tr;
    __asm__ volatile("str %0":"=r"(tr));
    return tr==0x28 && tss.iomap>limit;
}
static int entry_frame(const uint64_t *frame,unsigned count) {
    return active && (uintptr_t)frame==(uintptr_t)entry_stack+sizeof entry_stack-count*8;
}
/* Validate an entire range in one known mapped page before copying.
 * Kernel mappings and the RX code page are never writable destinations. */
int user_access(const struct process *p,uint64_t ptr,uint64_t len,int write) {
    if(!p||!len)return 0;
    return paging_image_access(&p->space,ptr,len,write)||(!write&&p->code&&ptr>=USER_CODE&&ptr<USER_CODE+USER_PAGE&&len<=USER_CODE+USER_PAGE-ptr)||
           (!p->space.stack_top&&ptr>=USER_STACK&&ptr<USER_STACK+USER_PAGE&&len<=USER_STACK+USER_PAGE-ptr)||
           (p->data&&ptr>=USER_DATA&&ptr<USER_DATA+USER_PAGE&&len<=USER_DATA+USER_PAGE-ptr);
}
static int user_range(uint64_t ptr,uint64_t len) {
    return len<=64&&user_access(active,ptr,len,0);
}
static void save_context(const uint64_t *f) {
    if(!entry_frame(f,20)||f[16]!=0x23||f[19]!=0x1b)user_test_fault();
    for(unsigned i=0;i<20;i++)active->context[i]=f[i];
    active->context_ready=1;
}
_Noreturn void user_timer_dispatch(uint64_t *f) {
    if(!scheduled)user_test_fault();
    save_context(f);
    active->preemptions++;
    active->state=PROCESS_READY;
    user_leave(2);
}
void user_syscall_dispatch(uint64_t *f) {
    if(mp_syscall(f))return;
    if(!entry_frame(f,20)||f[16]!=0x23||f[19]!=0x1b)user_test_fault();
    active->syscalls++;
    uint64_t number=f[14],ptr=f[9],len=f[10];
    switch(number){
        case 0:f[14]=0x4748;break;
        case 1: {
            uint8_t buf[64];
            if(!user_range(ptr,len)){f[14]=(uint64_t)-14;break;}
            f[14]=0;
            if(!paging_copy_from(buf,ptr,len)){f[14]=(uint64_t)-14;break;}
            for(uint64_t i=0;i<len;i++)f[14]+=buf[i];
            break;
        }
        case 2:active->status=ptr;user_leave(0);
        case 3:f[14]=active->pid;break;
        case 4:f[14]=timer_ticks;break;
        case 87:f[14]=paging_cpu_features();break;
        case 5:
            if(!scheduled||ptr>100||!ptr){f[14]=(uint64_t)-22;break;}
            f[14]=0;
            save_context(f);
            active->sleep_start=timer_ticks;
            active->wake_tick=timer_ticks+ptr;
            active->sleeps++;
            active->state=PROCESS_SLEEPING;
            user_leave(2);
        default:
            if(number>=IPC_FIRST&&number<=IPC_LAST){
                if(!scheduled){f[14]=(uint64_t)-22;break;}
                save_context(f);
                uint64_t result;
                if(ipc_call(active,number,ptr,&result))user_leave(2);
                f[14]=result;
            }else if(number>=VFS_FIRST&&number<=VFS_LAST)f[14]=(uint64_t)vfs_call(active,number,ptr,len,f[11]);
            else if(number==21){
                if(len>256)f[14]=(uint64_t)-22;
                else if(len&&!user_access(active,ptr,len,0))f[14]=(uint64_t)-14;
                else{uint8_t buf[256];if(!paging_copy_from(buf,ptr,len))f[14]=(uint64_t)-14;
                    else{console_text(buf,(size_t)len);f[14]=len;}}
            }else if(number>=GUI_FIRST&&number<=GUI_LAST)f[14]=(uint64_t)gui_call(active,number,ptr,len,f[11]);
            else if(number==28){
                int r=scheduled?process_gui_request(active,ptr,len,f[11]):-13;
                if(r)f[14]=(uint64_t)(int64_t)r;
                else{save_context(f);active->state=PROCESS_READY;user_leave(2);}
            }else if(number==29)f[14]=(uint64_t)vfs_call(active,number,ptr,len,f[11]);
            else if(number>=30&&number<=39)f[14]=(uint64_t)net_call(active,number,ptr,len,f[11]);
            else f[14]=(uint64_t)-38;
            break;
    }
}
_Noreturn void user_fault_dispatch(uint64_t *f) {
    mp_fault(f);
    if(!entry_frame(f,7)||f[3]!=0x23||f[6]!=0x1b)user_test_fault();
    active->fault_vector=f[0];active->fault_error=f[1];
    if(active->fault_vector==14)__asm__ volatile("mov %%cr2,%0":"=r"(active->fault_address));
    user_leave(1);
}

int user_execute(struct process *p,uint64_t arg) {
    uint64_t flags;
    __asm__ volatile("pushfq; pop %0":"=r"(flags));
    if(active||p->state!=PROCESS_READY||(flags&(1u<<9))||!paging_space_enter(&p->space))return 0;
    p->state=PROCESS_RUNNING;p->status=p->fault_vector=p->fault_error=p->fault_address=0;p->syscalls=0;
    active=p;
    uint64_t result=user_enter(p->entry,USER_STACK+USER_PAGE,arg);
    active=0;
    if(!paging_user_leave(&p->space))user_test_fault();
    if(result>1)user_test_fault();
    p->state=result?PROCESS_FAULTED:PROCESS_EXITED;
    vfs_finish(p);gui_finish(p);net_finish(p);
    return 1;
}
int user_resume_process(struct process *p) {
    uint64_t flags;
    __asm__ volatile("pushfq; pop %0":"=r"(flags));
    if(active||!p->context_ready||p->state!=PROCESS_READY||
       (flags&(1u<<9))||!paging_space_enter(&p->space))return 0;
    active=p;scheduled=1;p->state=PROCESS_RUNNING;
    uint64_t result=user_resume(p->context);
    scheduled=0;active=0;
    if(!paging_user_leave(&p->space))user_test_fault();
    if(result==0)p->state=PROCESS_EXITED;
    else if(result==1)p->state=PROCESS_FAULTED;
    else if(result!=2||(p->state!=PROCESS_READY&&p->state!=PROCESS_SLEEPING&&p->state!=PROCESS_BLOCKED))user_test_fault();
    if(result<2){vfs_finish(p);gui_finish(p);net_finish(p);}
    return 1;
}
int user_test(void) {
    unsigned before=physical_available();
    size_t size=(uintptr_t)user_program_end-(uintptr_t)user_program_start;
    /* TSS installed before the protected IDT is published. */
    static const struct {uint64_t vector,error,address;} expected[]={
        {0,0,0},{14,5,0x100000},{14,7,USER_CODE},{14,21,USER_STACK},
        {13,0,0},{13,0,0},{14,4,0x40001000},{13,0x102,0},{14,7,0x1000000}
    };
    for(unsigned mode=0;mode<sizeof expected/sizeof expected[0];mode++){
        struct process p={0};
        if(!process_prepare(&p,user_program_start,size,0,0,USER_CODE)||!user_execute(&p,mode))return 0;
        if(p.state!=(mode?PROCESS_FAULTED:PROCESS_EXITED)||p.status||
           p.fault_vector!=expected[mode].vector||p.fault_error!=expected[mode].error||
           p.fault_address!=expected[mode].address||p.syscalls!=(mode?0:10)||!process_release(&p))return 0;
    }
    /* The high image is present in every process root, but supervisor-only.
     * The trusted fixture receives the current address, never a fixed guess. */
    extern char __text_start[];
    uintptr_t target=(uintptr_t)__text_start;
    for(unsigned write=0;write<2;write++){
        struct process p={0};
        if(!process_prepare(&p,user_program_start,size,0,0,USER_CODE)||!user_execute(&p,target|write))return 0;
        if(p.state!=PROCESS_FAULTED||p.status||p.fault_vector!=14||p.fault_error!=(5|write*2)||
           p.fault_address!=target||p.syscalls||!process_release(&p))return 0;
    }
    return physical_available()==before;
}
