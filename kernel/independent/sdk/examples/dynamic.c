#include <stdint.h>
#include <ghost_abi.h>
extern long counter;
extern long ghost_add(long);
extern long ghost_local(void);
static long (*volatile call_add)(long)=ghost_add;
static long local=17;
static long *volatile localptr=&local;
static long sys(long n,long a,long b,long c){
    __asm__ volatile("int $0x80":"+a"(n):"D"(a),"S"(b),"d"(c):"cc","memory");return n;
}
static _Noreturn void stop(long code){sys(2,code,0,0);for(;;)__asm__ volatile("ud2");}
__attribute__((force_align_arg_pointer)) void _start(long arg){
    if(sys(GHOST_ABI_QUERY,0,0,0)!=GHOST_ABI_REVISION)stop(8);
    if(counter!=7||*localptr!=17||call_add(10)!=28||counter!=8||ghost_local()!=12||ghost_add(1)!=21)stop(1);
    if(arg==5){
        static const char path[]="/tmp/dynapp";
        /* Successful exec must reset private library data and relocations. */
        sys(67,(long)path,sizeof path-1,6);stop(7);
    }
    if(arg==1){
        /* Execute a child of the same image; its library data must start clean. */
        static const char path[]="/tmp/dynapp";
        long pid=sys(66,(long)path,sizeof path-1,2);
        if(pid<0)stop(2);
        long status=sys(61,pid,0,0);
        if((status>>32)!=pid||(uint32_t)status||counter!=9||ghost_local()!=13)stop(3);
    }
    if(arg==3){*(volatile unsigned char *)(uintptr_t)0x400a1000=0;stop(4);}
    if(arg==4){((void(*)(void))(uintptr_t)&counter)();stop(5);}
    static const char msg[]="Native dynamic ELF symbols relocations PASS\n";
    if(sys(21,(long)msg,sizeof msg-1,0)!=sizeof msg-1)stop(6);
    stop(0);
}
