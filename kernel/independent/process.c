#include "process.h"
#include "elf.h"
#include "memory.h"
#include "user.h"
#include "timer.h"
#include "ipc.h"
#include "gui.h"
#include "net.h"
#include "ramfs.h"
#include "console.h"
static struct process table[PROCESS_MAX];
static unsigned next_pid=1;
static void zero_page(uintptr_t page) {
    for(unsigned i=0;i<USER_PAGE;i++)((volatile uint8_t *)page)[i]=0;
}
static int release_page(uintptr_t page) {
    if(!page)return 1;
    zero_page(page);return physical_free(page);
}
int process_release(struct process *p) {
    if(p->ipc_member||p->state==PROCESS_RUNNING||p->state==PROCESS_SLEEPING||p->state==PROCESS_BLOCKED)return 0;
    for(unsigned i=0;i<VFS_FDS;i++)if(p->fds[i].node)return 0;
    if(!paging_space_destroy(&p->space))return 0;
    int ok=1;
    if(!release_page(p->code))ok=0;
    if(!release_page(p->stack))ok=0;
    if(!release_page(p->data))ok=0;
    *p=(struct process){0};
    return ok;
}
int process_prepare(struct process *p,const uint8_t *code,size_t code_size,
                    const uint8_t *data,size_t data_size,uintptr_t entry) {
    if(p->state!=PROCESS_EMPTY||p->code||p->stack||p->data||p->space.root||
       !code||!code_size||code_size>USER_PAGE||data_size>USER_PAGE||
       (data_size&&!data)||entry<USER_CODE||entry-USER_CODE>=code_size)return 0;
    p->code=physical_alloc();p->stack=physical_alloc();
    if(data)p->data=physical_alloc();
    if(!p->code||!p->stack||(data&&!p->data)||
       !paging_space_create(&p->space,p->code,p->stack,p->data)){
        process_release(p);return 0;
    }
    for(size_t i=0;i<code_size;i++)((uint8_t *)p->code)[i]=code[i];
    for(size_t i=0;i<data_size;i++)((uint8_t *)p->data)[i]=data[i];
    p->entry=entry;p->state=PROCESS_READY;
    return 1;
}
int process_map_libraries(struct process *p,const struct elf_image *e,int runtime){
    if(!e->linked||(!e->module_mask&&!e->pie))return 0;
    for(unsigned i=0;i<ELF_MODULES;i++)if(e->module_mask&(1u<<i)){
        const struct elf_module *m=&e->modules[i];
        if(!paging_image_map(&p->space,m->bias+0x1000,m->code,m->code_size,m->code_size,0)||
           !paging_image_map(&p->space,m->bias+0x10000,m->data,m->data_size,m->mem_size,1))goto fail;
    }
    for(unsigned i=0;i<e->reloc_count;i++)if(!paging_image_reloc(&p->space,e->reloc[i].address,e->reloc[i].value))goto fail;
    return 1;
fail:
    if(runtime&&!paging_library_clear(&p->space))user_test_fault();
    return 0;
}
int process_prepare_image(struct process *p,const struct elf_image *e){
    if(!e->extended)return process_prepare(p,e->code,e->code_size,e->data,e->data_size,e->entry);
    if(p->state!=PROCESS_EMPTY||p->space.root||p->stack||(e->dynamic&&!e->linked))return 0;
    p->stack=physical_alloc();
    if(!p->stack||!paging_space_create(&p->space,0,p->stack,0)||
       (e->pie&&!paging_pie_layout(&p->space,p->stack))||
       !paging_image_map(&p->space,e->bias+e->code_addr,e->code,e->code_size,e->code_size,0)||
       !paging_image_map(&p->space,e->bias+e->data_addr,e->data,e->data_size,e->data_mem_size,1))goto fail;
    if(e->dynamic&&!process_map_libraries(p,e,0))goto fail;
    p->entry=e->bias+e->entry;p->state=PROCESS_READY;return 1;
fail:
    process_release(p);return 0;
}
int process_clone(struct process *dst,struct process *src){
    if(dst->state!=PROCESS_EMPTY||dst->space.root||src->ipc_member||!src->stack)return 0;
    dst->stack=physical_alloc();
    if(src->code)dst->code=physical_alloc();
    if(src->data)dst->data=physical_alloc();
    if(!dst->stack||(src->code&&!dst->code)||(src->data&&!dst->data))goto fail;
    for(unsigned i=0;i<USER_PAGE;i++){
        ((uint8_t *)dst->stack)[i]=((uint8_t *)src->stack)[i];
        if(src->code)((uint8_t *)dst->code)[i]=((uint8_t *)src->code)[i];
        if(src->data)((uint8_t *)dst->data)[i]=((uint8_t *)src->data)[i];
    }
    if(!paging_space_clone(&dst->space,&src->space,dst->code,dst->stack,dst->data)||!paging_mp_space(&dst->space))goto fail;
    dst->entry=src->entry;dst->state=PROCESS_READY;return 1;
fail:
    process_release(dst);return 0;
}
static struct process *find(unsigned pid) {
    if(!pid)return 0;
    for(unsigned i=0;i<PROCESS_MAX;i++)if(table[i].pid==pid)return &table[i];
    return 0;
}
const struct process *process_lookup(unsigned pid){return find(pid);}
unsigned process_spawn_elf(const uint8_t *image,size_t size) {
    struct elf_image e;
    if(next_pid==UINT32_MAX||!elf_validate(image,size,&e))return 0;
    for(unsigned i=0;i<PROCESS_MAX;i++){
        if(table[i].state!=PROCESS_EMPTY)continue;
        if(!process_prepare_image(&table[i],&e))return 0;
        return table[i].pid=next_pid++;
    }
    return 0;
}
int process_net_allow(unsigned pid,unsigned caps){
    struct process *p=find(pid);
    if(!p||p->state!=PROCESS_READY||p->context_ready)return 0;
    if(!caps||(caps&~3u))return 0;
    p->net_allowed=caps;return 1;
}
int process_run(unsigned pid,uint64_t arg) {
    struct process *p=find(pid);
    if(!p||p->state!=PROCESS_READY||p->context_ready)return 0;
    return user_execute(p,arg);
}
int process_reap(unsigned pid) {
    struct process *p=find(pid);
    return p&&(p->state==PROCESS_EXITED||p->state==PROCESS_FAULTED)&&process_release(p);
}
extern const uint8_t user_elf_start[],user_elf_end[];
static uint8_t malformed[65536];
static void copy_image(size_t n) {
    for(size_t i=0;i<n;i++)malformed[i]=user_elf_start[i];
}
int process_test(void) {
    size_t size=(uintptr_t)user_elf_end-(uintptr_t)user_elf_start;
    unsigned before=physical_available();
    struct elf_image e;
    if(size>sizeof malformed||!elf_validate(user_elf_start,size,&e))return 0;
    /* Corrupt actual linked ELF fields; rejected images must allocate nothing. */
    const unsigned offsets[]={0,4,5,16,18,26,32,54,56,64,68,72,80,98,105,112};
    for(unsigned i=0;i<sizeof offsets/sizeof offsets[0];i++){
        copy_image(size);malformed[offsets[i]]^=0xff;
        if(process_spawn_elf(malformed,size)||physical_available()!=before)return 0;
    }
    if(process_spawn_elf(user_elf_start,63)||process_spawn_elf(user_elf_start,128)||
       process_spawn_elf(user_elf_start,0)||physical_available()!=before)return 0;
    unsigned a=process_spawn_elf(user_elf_start,size),b=process_spawn_elf(user_elf_start,size);
    unsigned c=process_spawn_elf(user_elf_start,size),d=process_spawn_elf(user_elf_start,size);
    const struct process *pa=process_lookup(a),*pb=process_lookup(b);
    if(!a||!b||!c||!d||!pa||!pb||a==b||pa->space.root==pb->space.root||
       pa->code==pb->code||pa->data==pb->data||pa->stack==pb->stack||
       process_spawn_elf(user_elf_start,size)||process_reap(a)||process_run(0,0))return 0;
    volatile uint64_t *da=(volatile uint64_t *)pa->data,*db=(volatile uint64_t *)pb->data;
    if(da[0]!=0x12345678||db[0]!=0x12345678||da[1]||db[1])return 0;
    if(!process_run(a,a)||pa->state!=PROCESS_EXITED||pa->status||pa->syscalls!=2||
       da[0]!=a||da[1]!=0x4748||db[0]!=0x12345678||db[1]||process_run(a,a))return 0;
    if(!process_run(c,0)||process_lookup(c)->state!=PROCESS_FAULTED||
       process_lookup(c)->fault_vector!=13||process_lookup(c)->fault_error)return 0;
    if(!process_run(b,b)||pb->state!=PROCESS_EXITED||pb->status||pb->syscalls!=2||
       db[0]!=b||db[1]!=0x4748||da[0]!=a)return 0;
    if(!process_run(d,d)||process_lookup(d)->state!=PROCESS_EXITED||process_lookup(d)->status)return 0;
    if(!process_reap(a)||!process_reap(b)||!process_reap(c)||!process_reap(d)||
       process_lookup(a)||process_reap(a)||physical_available()!=before)return 0;
    unsigned again=process_spawn_elf(user_elf_start,size);
    return again>d&&process_run(again,again)&&process_lookup(again)->state==PROCESS_EXITED&&
        !process_lookup(again)->status&&process_reap(again)&&physical_available()==before;
}

/* Single-CPU dispatcher: all scheduling transitions execute with IF clear.
 * Timer IRQ and blocking syscalls return to this supervisor continuation. */
static unsigned idle_count;
static int schedule_batch(const unsigned *ids,const uint64_t *args,unsigned count) {
    uint64_t start=timer_ticks;
    if(!count||count>PROCESS_MAX)return 0;
    struct process *batch[PROCESS_MAX];
    for(unsigned i=0;i<count;i++){
        struct process *p=find(ids[i]);
        if(!p||p->state!=PROCESS_READY||p->context_ready)return 0;
        for(unsigned j=0;j<i;j++)if(batch[j]==p)return 0;
        batch[i]=p;
    }
    for(unsigned i=0;i<count;i++){
        struct process *p=batch[i];
        p->context[9]=args[i]; /* RDI */
        p->context[15]=p->entry;p->context[16]=0x23;
        p->context[17]=0x202;p->context[18]=USER_STACK+USER_PAGE;p->context[19]=0x1b;
        p->context_ready=1;
    }
    if(!timer_schedule_enable())return 0;
    unsigned cursor=count-1;
    for(;;){
        unsigned live=0,next=count;
        uint64_t now=timer_ticks;
        for(unsigned i=0;i<count;i++){
            struct process *p=batch[i];
            if(p->state==PROCESS_SLEEPING&&now-p->sleep_start>=p->wake_tick-p->sleep_start){
                p->sleep_elapsed=now-p->sleep_start;p->state=PROCESS_READY;
            }
            if(p->state==PROCESS_READY||p->state==PROCESS_SLEEPING||p->state==PROCESS_BLOCKED)live++;
        }
        if(!live)break;
        if(now-start>500)user_test_fault();
        for(unsigned step=1;step<=count;step++){
            unsigned i=(cursor+step)%count;
            if(batch[i]->state==PROCESS_READY){next=i;break;}
        }
        if(next==count){
            idle_count++;
            __asm__ volatile("sti; hlt; cli":::"memory");
            continue;
        }
        cursor=next;
        if(!user_resume_process(batch[next]))user_test_fault();
        if(batch[next]->state==PROCESS_EXITED||batch[next]->state==PROCESS_FAULTED)ipc_finish(batch[next]);
    }
    return timer_schedule_disable();
}
int process_schedule_test(void) {
    size_t size=(uintptr_t)user_elf_end-(uintptr_t)user_elf_start;
    unsigned before=physical_available();
    unsigned ids[4];
    const uint64_t args[]={0x100,0x101,0x102,0x103};
    for(unsigned i=0;i<4;i++)if(!(ids[i]=process_spawn_elf(user_elf_start,size)))return 0;
    if(!schedule_batch(ids,args,4))return 0;
    for(unsigned i=0;i<4;i++){
        const struct process *p=process_lookup(ids[i]);
        if(!p)return 0;
        const volatile uint64_t *data=(const volatile uint64_t *)p->data;
        if(i==3){
            if(p->state!=PROCESS_FAULTED||p->fault_vector!=13||p->fault_error)return 0;
        }else{
            if(p->state!=PROCESS_EXITED||p->status||data[0]!=ids[i]||data[1]!=0x4748)return 0;
            if(i<2&&p->preemptions<2)return 0;
            if(i==2&&(p->sleeps!=1||p->sleep_elapsed<30))return 0;
        }
        if(!process_reap(ids[i]))return 0;
    }
    if(physical_available()!=before||!idle_count)return 0;
    /* All sleeping: no runnable user context until a timer wakeup. */
    unsigned old_idle=idle_count;
    const uint64_t sleep_args[]={0x102,0x102};
    for(unsigned i=0;i<2;i++)if(!(ids[i]=process_spawn_elf(user_elf_start,size)))return 0;
    if(!schedule_batch(ids,sleep_args,2)||idle_count<=old_idle)return 0;
    for(unsigned i=0;i<2;i++){
        const struct process *p=process_lookup(ids[i]);
        if(!p||p->state!=PROCESS_EXITED||p->status||p->sleeps!=1||p->sleep_elapsed<30||
           !process_reap(ids[i]))return 0;
    }
    return physical_available()==before;
}

/* Explicitly provision one group; no user can attach itself. */
int ipc_test(void) {
    size_t size=(uintptr_t)user_elf_end-(uintptr_t)user_elf_start;
    unsigned before=physical_available(),ids[4];
    const uint64_t args[]={0x200,0x201,0x202,0x203};
    if(!ipc_open()||ipc_open())return 0;
    for(unsigned i=0;i<4;i++){
        ids[i]=process_spawn_elf(user_elf_start,size);
        if(!ids[i]||(i<3&&!ipc_join(find(ids[i]))))return 0;
    }
    if(ipc_join(find(ids[0]))||ipc_close()||!schedule_batch(ids,args,4))return 0;
    volatile uint64_t *shared=(volatile uint64_t *)ipc_frame();
    if(shared[0]!=3||shared[1]!=0x4748)return 0;
    for(unsigned i=0;i<4;i++){
        const struct process *p=process_lookup(ids[i]);
        if(!p||p->ipc_member)return 0;
        if(i==3){
            if(p->state!=PROCESS_FAULTED||p->fault_vector!=14||p->fault_error!=4||
               p->fault_address!=IPC_SHARED)return 0;
        }else if(p->state!=PROCESS_EXITED||p->status||!p->ipc_blocks||p->ipc_blocks!=p->ipc_wakes)return 0;
        if(!process_reap(ids[i]))return 0;
    }
    if(!ipc_close()||physical_available()!=before)return 0;
    /* Owner death, FIFO handoff, and group memory reset. */
    const uint64_t death_args[]={0x204,0x205};
    if(!ipc_open())return 0;
    shared=(volatile uint64_t *)ipc_frame();
    if(shared[0]||shared[1])return 0;
    for(unsigned i=0;i<2;i++){
        ids[i]=process_spawn_elf(user_elf_start,size);
        if(!ids[i]||!ipc_join(find(ids[i])))return 0;
    }
    if(!schedule_batch(ids,death_args,2))return 0;
    const struct process *a=process_lookup(ids[0]),*b=process_lookup(ids[1]);
    if(!a||!b||a->state!=PROCESS_FAULTED||a->fault_vector!=13||a->fault_error||
       b->state!=PROCESS_EXITED||b->status||!b->ipc_blocks||b->ipc_blocks!=b->ipc_wakes||
       shared[0]!=0x99)return 0;
    return process_reap(ids[0])&&process_reap(ids[1])&&ipc_close()&&physical_available()==before;
}

int vfs_test(void) {
    size_t size=(uintptr_t)user_elf_end-(uintptr_t)user_elf_start;
    unsigned before=physical_available();
    if(!vfs_init()||vfs_init()||!vfs_clean())return 0;
    unsigned a=process_spawn_elf(user_elf_start,size);
    if(!a||!process_run(a,0x300)||process_lookup(a)->state!=PROCESS_EXITED||
       process_lookup(a)->status||!process_reap(a))return 0;
    unsigned ids[2]={process_spawn_elf(user_elf_start,size),process_spawn_elf(user_elf_start,size)};
    const uint64_t args[]={0x301,0x302};
    if(!ids[0]||!ids[1]||!schedule_batch(ids,args,2))return 0;
    const struct process *p=process_lookup(ids[0]),*q=process_lookup(ids[1]);
    if(!p||!q||p->state!=PROCESS_FAULTED||p->fault_vector!=13||p->fault_error||
       q->state!=PROCESS_EXITED||q->status||!process_reap(ids[0])||!process_reap(ids[1]))return 0;
    a=process_spawn_elf(user_elf_start,size);
    return a&&process_run(a,0x303)&&process_lookup(a)->state==PROCESS_EXITED&&
        !process_lookup(a)->status&&process_reap(a)&&vfs_clean()&&physical_available()==before;
}

/* Foreground execution with a bounded lifetime, independent of test batches.
 * No IPC membership is granted; no permanent blocked state is supported. */
int process_foreground(unsigned pid,uint64_t arg){
    struct process *p=find(pid);
    if(!p||p->state!=PROCESS_READY||p->context_ready||p->ipc_member)return 0;
    p->context[9]=arg;p->context[15]=p->entry;p->context[16]=0x23;
    p->context[17]=0x202;p->context[18]=USER_STACK+USER_PAGE;p->context[19]=0x1b;
    p->context_ready=1;
    if(!timer_schedule_enable())user_test_fault();
    uint64_t start=timer_ticks;
    int result=1;
    while(p->state==PROCESS_READY||p->state==PROCESS_SLEEPING){
        uint64_t now=timer_ticks;
        if(now-start>=200){
            p->state=PROCESS_FAULTED;p->status=124;vfs_finish(p);gui_finish(p);net_finish(p);result=2;break;
        }
        if(p->state==PROCESS_SLEEPING){
            if(now-p->sleep_start>=p->wake_tick-p->sleep_start){
                p->sleep_elapsed=now-p->sleep_start;p->state=PROCESS_READY;
            }else{__asm__ volatile("sti; hlt; cli":::"memory");continue;}
        }
        if(!user_resume_process(p))user_test_fault();
    }
    if(p->state!=PROCESS_EXITED&&p->state!=PROCESS_FAULTED)user_test_fault();
    if(!timer_schedule_disable())user_test_fault();
    return result;
}


static unsigned gui_pids[PROCESS_MAX];
static uint8_t launch_image[RAMFS_FILE_MAX];
static int gui_add(const uint8_t *image,size_t size,unsigned kind,uint64_t arg,const char *path){
    unsigned slot=0;while(slot<PROCESS_MAX&&gui_pids[slot])slot++;
    if(slot==PROCESS_MAX)return -28;
    if(kind)for(unsigned i=0;i<PROCESS_MAX;i++)
        if(gui_pids[i]&&find(gui_pids[i])->gui_kind==kind)return -16;
    unsigned pid=process_spawn_elf(image,size);
    if(!pid)return -8;
    gui_pids[slot]=pid;
    struct process *p=find(pid);
    p->gui_allowed=1;p->gui_kind=kind;
    if(path){
        unsigned i=0;do{((char *)p->stack)[i]=path[i];}while(path[i++]);
        arg=USER_STACK;
    }
    p->context[9]=arg;p->context[15]=p->entry;p->context[16]=0x23;
    p->context[17]=0x202;p->context[18]=USER_STACK+USER_PAGE;p->context[19]=0x1b;
    p->context_ready=1;return (int)pid;
}
static int gui_empty(void){
    for(unsigned i=0;i<PROCESS_MAX;i++)if(gui_pids[i])return 0;
    return 1;
}
int process_gui_begin(const uint8_t *image,size_t size){
    if(!gui_empty())return 0;
    if(gui_add(image,size,0,0,0)<0)return 0;
    if(gui_add(image,size,0,1,0)<0){process_gui_end();return 0;}
    return 1;
}
int process_workspace_begin(const uint8_t *image,size_t size){
    return gui_empty()&&gui_add(image,size,1,0,0)>0;
}
/* Queue only a bounded launch request. Allocation occurs after returning to
 * the supervisor CR3, never while a user address space is active. */
int process_gui_request(struct process *p,uint64_t app,uint64_t ptr,uint64_t len){
    if(!p->gui_allowed||(p->gui_kind!=1&&p->gui_kind!=2))return -13;
    if(app!=1&&app!=2)return -22;
    if(p->gui_kind==2&&app!=2)return -13;
    if(app==1){if(len)return -22;}
    else{
        if(len<6||len>63)return -22;
        if(!user_access(p,ptr,len,0))return -14;
        const volatile char *s=(const volatile char *)(uintptr_t)ptr;
        if(s[0]!='/'||s[1]!='t'||s[2]!='m'||s[3]!='p'||s[4]!='/')return -13;
        for(unsigned i=0;i<len;i++){
            char c=s[i];
            if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='/'||c=='.'||c=='-'||c=='_'))return -22;
        }
        for(unsigned i=0;i<len;i++)p->launch_path[i]=s[i];
        p->launch_path[len]=0;
    }
    p->launch_app=(unsigned)app;return 0;
}
static void service_launch(struct process *p){
    if(!p->launch_app)return;
    unsigned app=p->launch_app;p->launch_app=0;
    int n=vfs_kread(app==1?"/bin/files":"/bin/editor",launch_image,sizeof launch_image);
    int result=n<0?n:gui_add(launch_image,(size_t)n,app+1,0,app==2?p->launch_path:0);
    p->context[14]=(uint64_t)(int64_t)result;
    for(unsigned i=0;i<sizeof p->launch_path;i++)p->launch_path[i]=0;
}
unsigned process_gui_step(void){
    unsigned live=0;
    for(unsigned i=0;i<PROCESS_MAX;i++){
        if(!gui_pids[i])continue;
        struct process *p=find(gui_pids[i]);
        if(!p)user_test_fault();
        if(p->state==PROCESS_SLEEPING&&timer_ticks-p->sleep_start>=p->wake_tick-p->sleep_start)
            p->state=PROCESS_READY;
        if(p->state==PROCESS_READY&&!user_resume_process(p))user_test_fault();
        if(p->state==PROCESS_EXITED||p->state==PROCESS_FAULTED){
            serial("gui process ");
            serial(p->state==PROCESS_FAULTED?"fault ":"exit ");
            console_number(p->state==PROCESS_FAULTED?p->fault_vector:p->status);serial("\r\n");
            if(!process_reap(gui_pids[i]))user_test_fault();
            gui_pids[i]=0;
        }else if(p->state==PROCESS_READY||p->state==PROCESS_SLEEPING){service_launch(p);live++;}
        else user_test_fault();
    }
    /* A newly launched process can occupy a slot already visited. */
    return !gui_empty()||live;
}
void process_gui_end(void){
    for(unsigned i=0;i<PROCESS_MAX;i++)if(gui_pids[i]){
        struct process *p=find(gui_pids[i]);
        if(!p||(p->state!=PROCESS_READY&&p->state!=PROCESS_SLEEPING))user_test_fault();
        p->state=PROCESS_FAULTED;p->status=125;
        vfs_finish(p);gui_finish(p);net_finish(p);
        if(!process_reap(gui_pids[i]))user_test_fault();
        gui_pids[i]=0;
    }
}
