#include "process.h"
#include "elf.h"
#include "memory.h"
#include "user.h"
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
    if(p->state==PROCESS_RUNNING)return 0;
    int ok=paging_space_destroy(&p->space);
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
        if(!process_prepare(&table[i],e.code,e.code_size,e.data,e.data_size,e.entry))return 0;
        return table[i].pid=next_pid++;
    }
    return 0;
}
int process_run(unsigned pid,uint64_t arg) {
    struct process *p=find(pid);
    if(!p||p->state!=PROCESS_READY)return 0;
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
    const unsigned offsets[]={0,4,5,16,18,24,32,54,56,64,68,72,80,96,105,112};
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
