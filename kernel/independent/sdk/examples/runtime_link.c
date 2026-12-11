#include <stdint.h>
#include <ghost_abi.h>
static volatile long keep=1;
static long sys(long n,long a,long b,long c){
    __asm__ volatile("int $0x80":"+a"(n):"D"(a),"S"(b),"d"(c):"cc","memory");return n;
}
static _Noreturn void stop(long code){sys(2,code,0,0);for(;;)__asm__ volatile("ud2");}
static long openlib(const char *s,long n){return sys(76,(long)s,n,0);}
static long sym(long h,const char *s,long n){return sys(77,h,(long)s,n);}
static void check(int v){if(!v)stop(1);}
__attribute__((force_align_arg_pointer)) void _start(long arg){
    check(keep==1&&sys(75,0,0,0)==GHOST_ABI_REVISION);
    check(sym(1,"chain",5)==-9);
    check(openlib("unknown.so",10)==-2);
    check(openlib((const char *)0xc0800000,4)==-14);
    long h=openlib("libghost.so",11);
    if(arg==9){check(h==-8&&sym(1,"chain",5)==-9&&sys(78,0,0,0)==0);stop(0);}
    check(h==1&&openlib("libghost.so",11)==1&&openlib("libextra.so",11)==2);
    long f=sym(h,"chain",5),g=sym(2,"leaf",4),d=sym(2,"leaf_state",10);
    check(f>0&&g>0&&d>0&&sym(1,"absent",6)==-2&&sym(3,"chain",5)==-9);
    check(sym(1,(const char *)0xc0800000,4)==-14);
    long (*chain)(long)=(void *)(uintptr_t)f;
    long (*leaf)(long)=(void *)(uintptr_t)g;
    volatile long *data=(void *)(uintptr_t)d;
    check(*data==3&&chain(4)==17&&leaf(4)==8&&*data==5);
    unsigned a,b,c,z;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(z):"a"(1),"c"(0));
    long randomized=sys(78,0,0,0);
    check(randomized==0||randomized==1);
    if(!(c&(1u<<30)))check(!randomized);
    char msg[]="Library address 00000000 random 0\n";
    for(unsigned i=0;i<8;i++)msg[16+i]="0123456789abcdef"[((unsigned long)f>>((7-i)*4))&15];
    msg[32]=(char)('0'+randomized);
    check(sys(21,(long)msg,sizeof msg-1,0)==sizeof msg-1);
    if(arg==1){
        static const char path[]="/tmp/rtlink";
        long pid=sys(66,(long)path,sizeof path-1,2);
        check(pid>0);
        long status=sys(61,pid,0,0);
        check((status>>32)==pid&&!(uint32_t)status&&*data==5&&chain(0)==15);
    }
    static const char pass[]="Runtime recursive library PASS\n";
    check(sys(21,(long)pass,sizeof pass-1,0)==sizeof pass-1);
    stop(0);
}
