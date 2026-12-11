#include <stdint.h>
#include <ghost_abi.h>
static long sys(long n,long a,long b,long c){
    __asm__ volatile("int $0x80":"+a"(n):"D"(a),"S"(b),"d"(c):"memory","cc");return n;
}
static _Noreturn void stop(long n){sys(2,n,0,0);for(;;)__asm__ volatile("ud2");}
static void check(int ok){if(!ok)stop(1);}
static volatile unsigned char anchor=1;
__attribute__((force_align_arg_pointer)) void _start(long expected){
    check(anchor==1&&sys(87,0,0,0)==expected&&sys(75,0,0,0)==GHOST_ABI_REVISION);
    /* AC set by Ring 3 must not bypass pointer checks. */
    __asm__ volatile("pushfq; orq $262144,(%%rsp); popfq":::"cc","memory");
    check(sys(87,0,0,0)==expected);
    check(sys(1,0x100000,4,0)==-14&&sys(1,0xc0800000,4,0)==-14);
    __asm__ volatile("pushfq; andq $-262145,(%%rsp); popfq":::"cc","memory");
    check(sys(1,-8,16,0)==-14&&sys(1,0x403fffff,2,0)==-14);
    long a=sys(42,2,3,0);check(a>0);
    volatile unsigned char *p=(void *)a;
    p[4095]=20;p[4096]=22;
    check(sys(1,a+4095,2,0)==42);
    check(sys(79,a+4096,1,0)==0&&sys(1,a+4095,2,0)==-14);
    check(sys(79,a+4096,1,3)==0&&sys(1,a+4095,2,0)==42);
    long f=sys(12,(long)"/tmp/copycheck",14,7);check(f>=0);
    check(sys(15,f,a+4095,2)==2&&sys(16,f,0,0)==0);
    check(sys(79,a+4096,1,1)==0&&sys(14,f,a+4095,2)==-14);
    check(sys(79,a+4096,1,3)==0&&sys(14,f,a+4095,2)==2);
    check(p[4095]==20&&p[4096]==22);
    check(sys(13,f,0,0)==0&&sys(19,(long)"/tmp/copycheck",14,0)==0);
    check(sys(43,a,2,0)==0);
    static const char msg[]="Supervisor protection and checked copies PASS\n";
    check(sys(21,(long)msg,sizeof msg-1,0)==sizeof msg-1);
    stop(0);
}
