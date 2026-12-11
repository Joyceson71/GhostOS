#include <stdint.h>
#include <ghost_abi.h>
static volatile uint64_t global=42;
static volatile uint64_t *volatile relative=&global;
static long sys(long n,long a,long b,long c){
    __asm__ volatile("int $0x80":"+a"(n):"D"(a),"S"(b),"d"(c):"memory","cc");return n;
}
static _Noreturn void stop(long n){sys(2,n,0,0);for(;;)__asm__ volatile("ud2");}
static void check(int ok){if(!ok)stop(1);}
static void print(const char *s,unsigned n){check(sys(21,(long)s,n,0)==n);}
#define SAY(s) print(s,sizeof(s)-1)
static void address(char *p,uintptr_t n){for(unsigned i=0;i<8;i++)p[i]="0123456789abcdef"[(n>>((7-i)*4))&15];}
__attribute__((force_align_arg_pointer)) void _start(long mode){
    uintptr_t rsp;__asm__ volatile("mov %%rsp,%0":"=r"(rsp));
    long heap=sys(41,0,0,0);
    check(heap>=0x40300000&&heap<0x403c0000);
    check(rsp>=0x403c0000&&rsp<0x40400000&&relative==&global&&global==42);
    char msg[]="PIE 00000000 heap 00000000 stack 00000000\n";
    address(msg+4,(uintptr_t)&global);address(msg+18,(uintptr_t)heap);address(msg+33,rsp);SAY(msg);
    if(mode==1){
        /* Protection on an unbacked reservation must reject a write. */
        long p=sys(42,1,3,0);check(p>0&&sys(79,p,1,1)==0);
        *(volatile char *)p=1;stop(2);
    }
    if(mode==3){
        long p=sys(42,1,3,0);check(p>0);*(volatile char *)p=1;
        check(sys(79,p,1,0)==0);
        stop(*(volatile char *)p);
    }
    if(mode==2){
        /* Four-page bounded stack: a deliberate fifth page must fault. */
        __asm__ volatile("sub $4096,%%rsp; movq $1,(%%rsp); sub $4096,%%rsp; movq $2,(%%rsp); sub $4096,%%rsp; movq $3,(%%rsp); sub $4096,%%rsp; movq $4,(%%rsp)":::"memory");
        stop(2);
    }
    check(sys(41,2,0,0)==heap+8192);
    volatile uint64_t *h=(void *)heap;h[0]=19;h[512]=21;
    long map=sys(42,2,3,0);check(map>0);
    volatile uint64_t *m=(void *)map;check(m[0]==0);m[0]=15;m[512]=17;
    check(sys(79,map,2,1)==0&&sys(79,map,2,7)==-22&&sys(79,map+1,1,3)==-22);
    check(m[0]==15&&sys(79,map,2,0)==0&&sys(1,map,1,0)==-14);
    check(sys(79,map,2,3)==0);m[0]=16;
    long shared=sys(81,1,0,0);check(shared>0);
    volatile uint64_t *sh=(void *)shared;*sh=7;
    static const char path[]="/tmp/vmfile";
    long fd=sys(12,(long)path,sizeof path-1,7);check(fd>=0);
    static const char value[]="test";
    check(sys(15,fd,(long)value,4)==4);
    long file=sys(80,(long)path,sizeof path-1,0);
    check(file>0&&*(volatile uint32_t *)file==0x74736574);
    *(volatile char *)file='X';
    char buf[4];check(sys(16,fd,0,0)==0&&sys(14,fd,(long)buf,4)==4&&buf[0]=='t');
    check(sys(13,fd,0,0)==0&&sys(19,(long)path,sizeof path-1,0)==0);
    check(*(volatile char *)file=='X');
    /* Grow stack through consecutive faults, then restore it. */
    __asm__ volatile("sub $4096,%%rsp; movq $77,(%%rsp); sub $4096,%%rsp; movq $88,(%%rsp); add $8192,%%rsp":::"memory");
    volatile uint64_t local=91;
    long pid=sys(82,0,0,0);
    check(pid>=0);
    if(!pid){
        check(global==42&&h[0]==19&&h[512]==21&&m[0]==16&&m[512]==17&&local==91&&*sh==7);
        __atomic_store_n(sh,8,__ATOMIC_RELEASE);
        while(__atomic_load_n(sh,__ATOMIC_ACQUIRE)!=9)sys(65,0,0,0);
        check(h[512]==21&&global==42);
        global=100;h[0]=200;m[0]=300;*(volatile char *)file='Y';local=400;
        __atomic_store_n(sh,10,__ATOMIC_RELEASE);
        check(global==100&&h[0]==200&&m[0]==300&&local==400&&*(volatile char *)file=='Y');
        stop(23);
    }
    while(__atomic_load_n(sh,__ATOMIC_ACQUIRE)!=8)sys(65,0,0,0);
    h[512]=22;global=43;
    __atomic_store_n(sh,9,__ATOMIC_RELEASE);
    long status=sys(61,pid,0,0);
    check((status>>32)==pid&&(uint32_t)status==23);
    check(global==43&&h[0]==19&&h[512]==22&&m[0]==16&&local==91&&*(volatile char *)file=='X'&&*sh==10);
    /* Child must not be able to bypass read-only COW protection. */
    check(sys(79,map,1,1)==0);
    pid=sys(82,0,0,0);check(pid>=0);
    if(!pid){m[0]=999;stop(2);}
    status=sys(61,pid,0,0);check((status>>32)==pid&&(uint32_t)status==142&&m[0]==16);
    check(sys(79,map,1,3)==0);m[0]=55;
    check(sys(43,map,2,0)==0&&sys(43,shared,1,0)==0&&sys(43,file,1,0)==0);
    SAY("PIE fork COW shared file protection PASS\n");stop(0);
}
