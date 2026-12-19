/* Freestanding GhostOS experimental kernel. No Linux or libc dependency. */
#include <stdint.h>
#include <stddef.h>
#include "memory.h"
#include "kasan.h"
#include "layout.h"
#include "paging.h"
#include "timer.h"
#include "scheduler.h"
#include "user.h"
#include "process.h"
#include "ipc.h"
#include "console.h"
#include "shell.h"
#include "pci.h"
#include "keyboard.h"
#include "graphics.h"
#include "mouse.h"
#include "wm.h"
#include "gui.h"
#include "net.h"
#include "usb.h"
#include "scsi.h"
#include "audio.h"
#include "storage.h"
#include "acpi.h"
#include "smp.h"
#include "mp_sched.h"

static _Noreturn void stop(unsigned code) {
#ifdef GHOST_TEST_EXIT
    __asm__ volatile("outl %0,%1" :: "a"(code),"Nd"((uint16_t)0xf4));
#else
    (void)code;
#endif
    for(;;)__asm__ volatile("cli; hlt");
}
_Noreturn void scheduler_fault(void) {
    serial("GHOST_NATIVE_SCHEDULER_INVALID\r\n");stop(0x11);
}
_Noreturn void user_test_fault(void) {
    serial("GHOST_NATIVE_USER_INVALID\r\n");stop(0x11);
}
uintptr_t kernel_virtual_base __attribute__((section(".layoutsecret"),aligned(4096)))=KERNEL_BASE;
/* A boot-wide compiler canary. It must be initialized exactly once,
 * before any instrumented frame exists. */
uintptr_t __stack_chk_guard __attribute__((section(".stacksecret"),aligned(4096)))=0x47484f5354475541ULL;
_Noreturn void __stack_chk_fail(void){
    serial("GHOST_NATIVE_STACK_CORRUPTION\r\n");stop(0x11);
}
static __attribute__((no_stack_protector)) void stack_secret_init(void){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(c&(1u<<30))for(unsigned i=0;i<10;i++){
        uintptr_t r;unsigned char ok;
        __asm__ volatile("rdrand %0; setc %1":"=r"(r),"=qm"(ok)::"cc");
        if(ok&&(r&~255ULL)){__stack_chk_guard=r&~255ULL;return;}
    }
    /* Deterministic fallback detects accidental damage, not a secret. */
}
#ifdef GHOST_TEST_CANARY
static __attribute__((noinline,stack_protect)) void corrupt_canary_test(void){
    __stack_chk_guard^=0x100;
    __asm__ volatile("":::"memory");
}
#endif
_Noreturn void memory_corruption(unsigned reason){
    __asm__ volatile("cli":::"memory");
    serial("GHOST_NATIVE_MEMORY_CORRUPTION ");
    serial(reason==MEM_CORRUPT_PAGE?"page-poison":reason==MEM_CORRUPT_REDZONE?"redzone":
           reason==MEM_CORRUPT_SLAB?"slab-poison":"metadata");
    serial("\r\n");stop(0x11);
}
static void hex(uint64_t value) {
    char text[17];
    for(unsigned i=0;i<16;i++)text[i]="0123456789abcdef"[(value>>(60-4*i))&15];
    text[16]=0;serial(text);
}
#ifdef GHOST_KASAN
_Noreturn void kasan_panic(uintptr_t addr,uintptr_t pc,unsigned size,unsigned write){
    __asm__ volatile("cli":::"memory");
    serial("GHOST_NATIVE_KASAN ");serial(write?"write":"read");
    serial(" address=");hex(addr);serial(" size=");hex(size);
    serial(" pc=");hex(pc);serial("\r\n");stop(0x11);
}
#endif
struct __attribute__((packed)) idt_gate {
    uint16_t low,selector;
    uint8_t ist,attributes;
    uint16_t middle;
    uint32_t high,reserved;
};
struct __attribute__((packed)) idt_pointer {uint16_t limit;uint64_t base;};
/* Three independently guarded emergency stacks for each supported CPU. */
static struct {uint8_t guard[4096],stack[8192];} emergency[8][3] __attribute__((aligned(4096)));
uintptr_t kernel_emergency_top(unsigned cpu,unsigned ist){
    return cpu<8&&ist>=1&&ist<=3?(uintptr_t)emergency[cpu][ist-1].stack+8192:0;
}
static struct idt_gate idt[256] __attribute__((aligned(4096)));
_Static_assert(sizeof idt==4096,"Dedicated IDT page");
volatile uint64_t breakpoint_count;
extern const uintptr_t exception_entries[33];
static void idt_init(void) {
    for(unsigned i=0;i<256;i++){
        uintptr_t addr=exception_entries[i<32?i:32];
        if(i==32)addr=(uintptr_t)timer_irq_entry;
        if(i==33)addr=(uintptr_t)keyboard_irq_entry;
        if(i==44)addr=(uintptr_t)mouse_irq_entry;
        if(i==39)addr=(uintptr_t)pic_spurious7_entry;
        if(i==47)addr=(uintptr_t)pic_spurious15_entry;
        if(i==0x50)addr=(uintptr_t)apic_irq_entry;
        if(i==0x51)addr=(uintptr_t)smp_irq_entry;
        if(i==0x52)addr=(uintptr_t)mp_timer_entry;
        if(i==0x53)addr=(uintptr_t)smp_tlb_irq_entry;
        if(i==0x54)addr=(uintptr_t)smp_sched_irq_entry;
        if(i==0x55)addr=(uintptr_t)smp_latency_irq_entry;
        if(i==0xff)addr=(uintptr_t)apic_spurious_entry;
        if(i==128)addr=(uintptr_t)user_syscall_entry;
        idt[i]=(struct idt_gate){(uint16_t)addr,8,i==8?1:i==2?2:i==18?3:0,i==128?0xee:0x8e,
            (uint16_t)(addr>>16),(uint32_t)(addr>>32),0};
    }
    struct idt_pointer ptr={sizeof idt-1,(uintptr_t)idt};
    __asm__ volatile("lidt %0"::"m"(ptr):"memory");
}
_Noreturn void exception_panic(uint64_t vector,uint64_t error,uint64_t rip) {
    if(vector==8||vector==2||vector==18){
        unsigned ist=vector==8?1:vector==2?2:3;
        uintptr_t sp;__asm__ volatile("mov %%rsp,%0":"=r"(sp));
        unsigned ok=0;
        for(unsigned cpu=0;cpu<8;cpu++){
            uintptr_t top=kernel_emergency_top(cpu,ist);
            if(sp>=top-8192&&sp<top)ok=1;
        }
        serial(ok?"Emergency IST verified\r\n":"Emergency IST invalid\r\n");
    }
    serial("GHOST_NATIVE_PANIC vector=");hex(vector);
    serial(" error=");hex(error);serial(" rip=");hex(rip);
    if(vector==14){
        uintptr_t address;
        __asm__ volatile("mov %%cr2,%0":"=r"(address));
        serial(" cr2=");hex(address);
    }
    serial("\r\n");
    stop(0x11);
}
extern uint8_t boot_stack_guard[];
extern int scheduler_guards(void),smp_guards(void),mp_sched_guards(void),user_guards(void);
extern int user_tss_init(void);
static int kernel_guards(void){
#ifndef GHOST_TEST_CANARY
    if(!paging_kernel_readonly((uintptr_t)&__stack_chk_guard))return 0;
#endif
    for(unsigned i=0;i<8;i++)for(unsigned j=0;j<3;j++)if(!paging_kernel_guard((uintptr_t)emergency[i][j].guard))return 0;
    return paging_kernel_readonly((uintptr_t)&kernel_virtual_base)&&paging_kernel_guard((uintptr_t)boot_stack_guard)&&scheduler_guards()&&
           smp_guards()&&mp_sched_guards()&&user_guards()&&paging_kernel_readonly((uintptr_t)idt);
}
#ifdef GHOST_TEST_MEMBENCH
static uint64_t bench_clock(void){
    unsigned lo,hi;
    __asm__ volatile("lfence; rdtsc; lfence":"=a"(lo),"=d"(hi)::"memory");
    return ((uint64_t)hi<<32)|lo;
}
static uintptr_t bench_pages[1024];
static void memory_benchmark(void){
    unsigned before=physical_available();
    uint64_t t=bench_clock();
    for(unsigned pass=0;pass<8;pass++){
        for(unsigned i=0;i<1024;i++){bench_pages[i]=physical_alloc();if(!bench_pages[i])stop(0x12);}
        for(unsigned i=0;i<1024;i++)if(!physical_free(bench_pages[i]))stop(0x12);
    }
    uint64_t page=bench_clock()-t;
    t=bench_clock();
    for(unsigned i=0;i<128;i++)if(!memory_audit())stop(0x12);
    uint64_t audit=bench_clock()-t;
    t=bench_clock();
    for(unsigned pass=0;pass<64;pass++){
        for(unsigned i=0;i<130;i++){bench_pages[i]=(uintptr_t)slab_alloc(24);if(!bench_pages[i])stop(0x12);}
        for(unsigned i=0;i<130;i++)if(!slab_free((void *)bench_pages[i]))stop(0x12);
    }
    uint64_t slab=bench_clock()-t;
    if(physical_available()!=before||!memory_audit())stop(0x12);
    serial("MEMBENCH page=");hex(page);serial(" audit=");hex(audit);serial(" slab=");hex(slab);serial("\r\n");
    stop(0x10);
}
#endif
#ifdef GHOST_TEST_MEMSTRESS
/* Exercise low-zone exhaustion, high-zone fallback and fragmented reuse. */
static uintptr_t stress_pages[12288];
static void allocator_stress(void){
    unsigned before=physical_available(),lo=physical_zone_available(0),hi=physical_zone_available(1);
    if(lo<130||lo>sizeof stress_pages/sizeof stress_pages[0]||!hi)stop(0x12);
    for(unsigned i=0;i<lo;i++){
        uintptr_t p=physical_alloc_zone(0);
        if(p<0x1000000||p>=0x4000000||(i&&p<=stress_pages[i-1]))stop(0x12);
        stress_pages[i]=p;*(volatile uint64_t *)p=i+1;
    }
    if(physical_zone_available(0)||physical_alloc_zone(0)||!memory_audit())stop(0x12);
    uintptr_t high=physical_alloc();
    if(high<0x4000000||physical_zone_available(1)!=hi-1)stop(0x12);
    if(!physical_free(high))stop(0x12);
    /* Return every third frame in reverse order; reuse must be ascending. */
    for(unsigned i=lo;i--;)if(i%3==0&&!physical_free(stress_pages[i]))stop(0x12);
    if(!memory_audit())stop(0x12);
    for(unsigned i=0;i<lo;i+=3){
        uintptr_t p=physical_alloc_zone(0);
        if(p!=stress_pages[i]||*(volatile uint64_t *)p)stop(0x12);
        *(volatile uint64_t *)p=i+1;
    }
    if(physical_alloc_zone(0)||!memory_audit())stop(0x12);
    for(unsigned i=lo;i--;){
        if(*(volatile uint64_t *)stress_pages[i]!=i+1||!physical_free(stress_pages[i]))stop(0x12);
    }
    if(physical_available()!=before||physical_zone_available(0)!=lo||physical_zone_available(1)!=hi||!memory_audit())stop(0x12);
    serial("GHOST_NATIVE_ALLOCATOR_STRESS_OK\r\n");stop(0x10);
}
#endif
#ifdef GHOST_TEST_RUNTIMEBENCH
static uint64_t runtime_clock(void){
    unsigned lo,hi;
    __asm__ volatile("lfence; rdtsc; lfence":"=a"(lo),"=d"(hi)::"memory");
    return ((uint64_t)hi<<32)|lo;
}
static uint8_t bench_data[266240];
static volatile uint32_t crc_sink;
static void runtime_bench(void){
    unsigned before=physical_available();
    for(unsigned i=0;i<sizeof bench_data;i++)bench_data[i]=(uint8_t)(i*37u+i/251u);
    uint64_t t=runtime_clock();
    for(unsigned i=0;i<32;i++)crc_sink=storage_crc(bench_data,sizeof bench_data);
    uint64_t crc=runtime_clock()-t;
    if(crc_sink!=0xe6f39f60u)stop(0x12);
    uintptr_t stack=physical_alloc();if(!stack)stop(0x12);
    t=runtime_clock();
    for(unsigned i=0;i<2048;i++){
        struct user_space s={0};
        if(!paging_space_create(&s,0,stack,0)||!paging_space_destroy(&s))stop(0x12);
    }
    uint64_t tables=runtime_clock()-t;
    if(!physical_free(stack)||physical_available()!=before||!memory_audit())stop(0x12);
    t=runtime_clock();
    for(unsigned i=0;i<100000;i++)thread_yield();
    uint64_t yield=runtime_clock()-t;
    serial("RUNTIMEBENCH crc=");hex(crc);serial(" tables=");hex(tables);serial(" yield=");hex(yield);serial("\r\n");stop(0x10);
}
#endif
static int memory_test(void) {
    unsigned before=physical_available();
    uintptr_t a=physical_alloc(),b=physical_alloc();
    if(!a||!b||a==b||physical_available()!=before-2)return 0;
    volatile uint64_t *p=(volatile uint64_t *)a,*q=(volatile uint64_t *)b;
    if(*p||*q)return 0;
    *p=0x47484f5354ULL;*q=0x12345678ULL;
    if(*p!=0x47484f5354ULL||*q!=0x12345678ULL)return 0;
    if(!physical_free(a)||physical_free(a)||physical_free(a+1)||physical_free(0x100000))return 0;
    uintptr_t again=physical_alloc();
    if(again!=a||*p||!physical_free(again)||!physical_free(b))return 0;
    return physical_available()==before;
}
static int boot_info_valid(uint32_t address) {
    /* Never inspect beyond the identity mapping or an unbounded tag list. */
    if(address<4096 || (address&7) || address>0x40000000u-16)return 0;
    const volatile uint32_t *words=(const volatile uint32_t *)(uintptr_t)address;
    uint32_t total=words[0];
    if(total<16 || (total&7) || total>1024*1024 ||
       total>0x40000000u-address || words[1])return 0;
    uint32_t offset=8;
    while(offset<=total-8) {
        const volatile uint32_t *tag=(const volatile uint32_t *)(uintptr_t)(address+offset);
        uint32_t type=tag[0], size=tag[1];
        if(size<8 || size>total-offset)return 0;
        if(type==0)return size==8&&offset+8==total;
        offset+=(size+7)&~7u;
    }
    return 0;
}
static __attribute__((unused)) unsigned root_hex(char ch){
    if(ch>='0'&&ch<='9')return (unsigned)(ch-'0');
    if(ch>='a'&&ch<='f')return (unsigned)(ch-'a'+10);
    return 16;
}
static __attribute__((unused)) unsigned boot_root_mode(uint32_t address,uint8_t root_id[16]){
    const uint32_t *words=(const uint32_t *)(uintptr_t)address;
    unsigned mode=0,seen=0;
    for(unsigned off=8;off<words[0]-8;){
        const uint32_t *tag=(const uint32_t *)(uintptr_t)(address+off);
        if(tag[0]==1){
            if(seen++)return 2; /* ambiguous command line: recovery */
            static const char root[]="ghost.root=nvme:",recovery[]="ghost.recovery=1",lab[]="ghost.hwlab=1";
            const char *arg=(const char *)(tag+2);
            unsigned n=tag[1]-8;
            if(n==sizeof lab){unsigned j=0;while(j<n&&arg[j]==lab[j])j++;if(j==n)mode=3;}
            if(n==sizeof recovery){unsigned i=0;while(i<n&&arg[i]==recovery[i])i++;if(i==n)mode=2;}
            unsigned len=sizeof root-1,i=0;
            while(i<len&&i<n&&arg[i]==root[i])i++;
            if(i==len){
                if(n!=len+33||arg[n-1])return 2;
                unsigned any=0;
                for(unsigned j=0;j<16;j++){
                    unsigned hi=root_hex(arg[len+2*j]),lo=root_hex(arg[len+2*j+1]);
                    if(hi>15||lo>15)return 2;
                    root_id[j]=(uint8_t)((hi<<4)|lo);any|=root_id[j];
                }
                if(!any)return 2;
                mode=1;
            }
        }
        off+=(tag[1]+7)&~7u;
    }
    return mode;
}
_Noreturn __attribute__((no_stack_protector)) void kernel_main(uint32_t magic,uint32_t info,uint32_t slide,uint32_t entropy) {
    if(slide>KERNEL_SLIDE_MAX||(slide&0x1fffff)||entropy>1||(!entropy&&slide))stop(0x11);
    kernel_virtual_base=KERNEL_BASE+slide;
    stack_secret_init();
    serial_init();
    serial("GhostOS independent kernel 0.0.41\r\n");
#ifdef GHOST_TEST_EXIT
    uintptr_t rip;__asm__ volatile("lea 0(%%rip),%0":"=r"(rip));
    serial("Kernel layout base=");hex(kernel_virtual_base);serial(" rip=");hex(rip);
    serial(entropy?" entropy=rdrand\r\n":" entropy=none\r\n");
#endif
    if(magic!=0x36d76289 || !boot_info_valid(info)) {
        serial("GHOST_NATIVE_BOOT_INVALID\r\n");
        stop(0x11);
    }
    uint64_t cr0,cr4;
    uint32_t low,high;
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("mov %%cr4,%0":"=r"(cr4));
    __asm__ volatile("rdmsr":"=a"(low),"=d"(high):"c"(0xc0000080u));
    if(!(cr0&(1ULL<<31)) || !(cr4&(1ULL<<5)) || !(low&(1U<<10))) {
        serial("GHOST_NATIVE_MODE_INVALID\r\n");
        stop(0x11);
    }
    serial("GHOST_NATIVE_LONG_MODE_OK\r\n");
    serial("GHOST_NATIVE_MULTIBOOT2_OK\r\n");
    if(!user_tss_init())user_test_fault();
    idt_init();
    __asm__ volatile("int3":::"memory");
    if(breakpoint_count!=1){serial("GHOST_NATIVE_IDT_INVALID\r\n");stop(0x11);}
    serial("GHOST_NATIVE_IDT_OK\r\n");
    if(!physical_init(info)||!memory_test()){
        serial("GHOST_NATIVE_MEMORY_INVALID\r\n");stop(0x11);
    }
    serial("GHOST_NATIVE_MEMORY_OK\r\n");
    if(!paging_protect()||!paging_layout_audit()||!kernel_guards()||!memory_test()||!slab_test()||!memory_audit()){
        serial("GHOST_NATIVE_PAGING_INVALID\r\n");stop(0x11);
    }
    (void)paging_cpu_harden();
#ifdef GHOST_EXPERIMENTAL_PCID
    if(!paging_context_test())user_test_fault();
#endif
    serial("GHOST_NATIVE_PAGING_OK\r\n");
#ifdef GHOST_HW_LAB
    if(!physical_pin_test()){serial("GHOST_NATIVE_PINNED_FRAMES_FAIL\r\n");stop(0x12);}
    serial("GHOST_NATIVE_PINNED_FRAMES_OK\r\n");
#endif
#ifdef GHOST_TEST_MEMBENCH
    memory_benchmark();
#endif
#ifdef GHOST_TEST_MEMSTRESS
    allocator_stress();
#endif
#ifdef GHOST_BAREMETAL
    /* Diagnostic only: do not start the normal shell or device drivers.
     * Show progress on the firmware-provided framebuffer if supported. */
    if(graphics_init(info))serial("GHOST NATIVE HARDWARE CHECK\r\n");
    serial("GHOST_NATIVE_BAREMETAL_BEGIN\r\n");
    (void)acpi_init(info);acpi_cpu_power_status();
    serial("CPU MODE IDT MEMORY PAGING PASS\r\n");
    if(!timer_test()){serial("GHOST_NATIVE_BAREMETAL_TIMER_FAIL\r\n");stop(0x11);}
    serial("TIMER PASS\r\n");
    serial("BSP invariant TSC Hz: ");console_number(timer_clock_hz());serial("\r\n");
    if(!scheduler_test()||!preemption_test())scheduler_fault();
    serial("SCHEDULER PASS\r\n");
    if(!user_test()||!paging_vm_test()||!memory_audit())user_test_fault();
    serial("USER ISOLATION AND VM PASS\r\n");
    pci_inventory();
    pci_ivrs_diagnostics();
    serial("GHOST_NATIVE_BAREMETAL_CORE_OK\r\n");
    serial("CORE TEST ONLY - REBOOT TO RETURN\r\n");
    stop(0x10);
#endif
    if(!timer_test()){
        serial("GHOST_NATIVE_TIMER_INVALID\r\n");stop(0x11);
    }
    serial("GHOST_NATIVE_TIMER_OK\r\n");
    if(!scheduler_test())scheduler_fault();
    serial("GHOST_NATIVE_SCHEDULER_OK\r\n");
    if(!preemption_test())scheduler_fault();
    serial("GHOST_NATIVE_PREEMPTION_OK\r\n");
#ifdef GHOST_TEST_RUNTIMEBENCH
    runtime_bench();
#endif
    if(!user_test())user_test_fault();
    serial("GHOST_NATIVE_USER_OK\r\n");
    if(!process_test())user_test_fault();
    serial("GHOST_NATIVE_PROCESS_ELF_OK\r\n");
    if(!process_schedule_test())user_test_fault();
    serial("GHOST_NATIVE_USER_SCHEDULER_OK\r\n");
    if(!ipc_test())user_test_fault();
    serial("GHOST_NATIVE_IPC_OK\r\n");
    if(!vfs_test())user_test_fault();
    serial("GHOST_NATIVE_VFS_OK\r\n");
    if(!keyboard_test())user_test_fault();
    serial("GHOST_NATIVE_KEYBOARD_DECODER_OK\r\n");
    if(!mouse_test())user_test_fault();
    serial("GHOST_NATIVE_MOUSE_DECODER_OK\r\n");
    if(!wm_test())user_test_fault();
    serial("GHOST_NATIVE_WM_OK\r\n");
    if(!gui_test())user_test_fault();
    serial("GHOST_NATIVE_GUI_OK\r\n");
    if(!net_test()||!net_socket_test())user_test_fault();
    serial("GHOST_NATIVE_NET_OK\r\n");
    if(!usb_test()||!scsi_test())user_test_fault();
    serial("GHOST_NATIVE_USB_OK\r\n");
    if(!audio_test())user_test_fault();
    serial("GHOST_NATIVE_AUDIO_OK\r\n");
    if(!storage_test())user_test_fault();
    serial("GHOST_NATIVE_STORAGE_OK\r\n");
    if(!acpi_test())user_test_fault();
    serial("GHOST_NATIVE_ACPI_OK\r\n");
    if(!smp_test())user_test_fault();
    serial("GHOST_NATIVE_SMP_OK\r\n");
    if(!mp_test())user_test_fault();
    serial("GHOST_NATIVE_MP_OK\r\n");
    if(!paging_vm_test())user_test_fault();
    serial("GHOST_NATIVE_VM_OK\r\n");
#ifdef GHOST_KASAN
    serial("GHOST_NATIVE_KASAN_ENABLED\r\n");
#if defined(GHOST_TEST_KASANREAD) || defined(GHOST_TEST_KASANWRITE) || defined(GHOST_TEST_KASANUNDER) || defined(GHOST_TEST_KASANWIDE)
    volatile uint8_t *a=slab_alloc(25),*keep=slab_alloc(25);
    if(!a||!keep)stop(0x12);
    a[24]=17;
#ifdef GHOST_TEST_KASANREAD
    if(!slab_free((void *)a))stop(0x12);
    (void)a[0];
#elif defined(GHOST_TEST_KASANUNDER)
    (void)a[-1];
#elif defined(GHOST_TEST_KASANWIDE)
    *(volatile uint16_t *)(a+24)=0;
#else
    a[25]=0;
#endif
    stop(0x12);
#endif
#ifdef GHOST_TEST_KASANPAGE
    uintptr_t f=physical_alloc();
    if(!f||!physical_free(f))stop(0x12);
    (void)*(volatile uint8_t *)f;
    stop(0x12);
#endif
#endif
#if defined(GHOST_TEST_REDHEAD) || defined(GHOST_TEST_REDTAIL) || defined(GHOST_TEST_SLABUAF)
    volatile uint8_t *p=slab_alloc(24),*keep=slab_alloc(24);
    if(!p||!keep)stop(0x12);
#ifdef GHOST_TEST_REDHEAD
    p[-1]=0;
    (void)slab_free((void *)p);
#elif defined(GHOST_TEST_REDTAIL)
    p[24]=0;
    (void)slab_free((void *)p);
#else
    if(!slab_free((void *)p))stop(0x12);
    p[0]=0;
    (void)slab_alloc(24);
#endif
    stop(0x12);
#endif
#ifdef GHOST_TEST_PAGEUAF
    uintptr_t frame=physical_alloc();
    if(!frame||!physical_free(frame))stop(0x12);
    *(volatile uint8_t *)frame=0;
    (void)physical_alloc();stop(0x12);
#endif
#if defined(GHOST_TEST_NMISTACK) || defined(GHOST_TEST_MCSTACK)
    /* Synthetic ring-0 vector entry with unusable interrupted RSP. */
#ifdef GHOST_TEST_NMISTACK
    __asm__ volatile("mov %0,%%rsp; int $2"::"r"((uintptr_t)boot_stack_guard+2048):"memory");
#else
    __asm__ volatile("mov %0,%%rsp; int $18"::"r"((uintptr_t)boot_stack_guard+2048):"memory");
#endif
    stop(0x12);
#endif
#ifdef GHOST_TEST_DOUBLEFAULT
    /* Force a fault with no usable current stack; IST1 must recover. */
    __asm__ volatile("mov %0,%%rsp; ud2"::"r"((uintptr_t)boot_stack_guard+2048):"memory");
    stop(0x12);
#endif
#ifdef GHOST_TEST_CANARY
    corrupt_canary_test();stop(0x12);
#endif
#if defined(GHOST_TEST_GUARD) || defined(GHOST_TEST_IDT) || defined(GHOST_TEST_LAYOUT) || defined(GHOST_TEST_ALIASWRITE) || defined(GHOST_TEST_ALIASEXEC)
    uintptr_t protected_target;
#ifdef GHOST_TEST_GUARD
    protected_target=(uintptr_t)boot_stack_guard;
#elif defined(GHOST_TEST_IDT)
    protected_target=(uintptr_t)idt;
#elif defined(GHOST_TEST_LAYOUT)
    protected_target=(uintptr_t)&kernel_virtual_base;
#else
    extern char __text_start[];
    protected_target=kernel_phys(__text_start);
#endif
    serial("GHOST_NATIVE_FAULT_TARGET address=");hex(protected_target);serial("\r\n");
#ifdef GHOST_TEST_ALIASEXEC
    __asm__ volatile("call *%0"::"r"(protected_target):"memory");
#else
    __asm__ volatile("movb $0,(%0)"::"r"(protected_target):"memory");
#endif
    stop(0x12);
#endif
#if defined(GHOST_TEST_SMEP) || defined(GHOST_TEST_SMAP)
    /* Dedicated disposable-guest negative test. A supervisor access
     * to a mapped user RX page must fault when the feature is enabled. */
    unsigned mask=paging_cpu_features();
#ifdef GHOST_TEST_SMEP
    if(!(mask&1))stop(0x12);
#else
    if(!(mask&2))stop(0x12);
#endif
    struct user_space probe={0};
    uintptr_t code=physical_alloc(),stack=physical_alloc();
    if(!code||!stack)stop(0x12);
    *(uint8_t *)code=0xc3;
    if(!paging_space_create(&probe,code,stack,0)||!paging_space_enter(&probe))stop(0x12);
    serial("GHOST_NATIVE_FAULT_TARGET address=");hex(0x40000000ULL);serial("\r\n");
#ifdef GHOST_TEST_SMEP
    __asm__ volatile("call *%0"::"r"(0x40000000ULL):"memory");
#else
    __asm__ volatile("movb (%0),%%al"::"r"(0x40000000ULL):"rax","memory");
#endif
    stop(0x12);
#endif
#if defined(GHOST_TEST_WRITE) || defined(GHOST_TEST_NX) || defined(GHOST_TEST_NULL) || defined(GHOST_TEST_RODATA)
    uintptr_t target;
#if defined(GHOST_TEST_WRITE)
    extern char __text_start[];
    target=(uintptr_t)__text_start;
#elif defined(GHOST_TEST_RODATA)
    extern char __ro_start[];
    target=(uintptr_t)__ro_start;
#elif defined(GHOST_TEST_NX)
    target=physical_alloc();
    if(!target)stop(0x12);
    *(volatile uint8_t *)target=0xc3; /* RET, if NX unexpectedly fails. */
#else
    target=0;
#endif
    serial("GHOST_NATIVE_FAULT_TARGET address=");hex(target);serial("\r\n");
#if defined(GHOST_TEST_NX)
    __asm__ volatile("call *%0"::"r"(target):"memory");
#elif defined(GHOST_TEST_NULL)
    __asm__ volatile("movb (%0),%%al"::"r"(target):"rax","memory");
#else
    __asm__ volatile("movb $0,(%0)"::"r"(target):"memory");
#endif
    stop(0x12);
#endif
#ifdef GHOST_TEST_PANIC
    __asm__ volatile("ud2");
    stop(0x12);
#endif
    serial("GHOST_NATIVE_BOOT_OK version=0.0.41 arch=x86_64\r\n");
#ifndef GHOST_TEST_EXIT
    (void)acpi_init(info);
    smp_boot_info(info);
    (void)graphics_init(info);
    uint8_t root_id[16]={0};
    unsigned mode=boot_root_mode(info,root_id);
    if(!shell_run(mode,root_id))user_test_fault();
#endif
    stop(0x10);
}
