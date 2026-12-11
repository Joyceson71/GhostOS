#include <stdint.h>
static long sys(long n,long a,long b,long c){
    __asm__ volatile("int $0x80":"+a"(n):"D"(a),"S"(b),"d"(c):"cc","memory");return n;
}
static _Noreturn void stop(long n){sys(2,n,0,0);for(;;)__asm__ volatile("ud2");}
static void check(int ok){if(!ok)stop(1);}
static long named(const char *s,long n,long pages){return sys(84,(long)s,n,pages);}
static long wait(long pid){long r=sys(61,pid,0,0);check((r>>32)==pid);return (uint32_t)r;}
static volatile uint64_t anchor=1;
__attribute__((force_align_arg_pointer)) void _start(long mode){
    check(anchor==1);
    static const char name[]="channel",path[]="/tmp/memnext",file[]="/tmp/lazyfile";
    if(mode==1){
        long addr=named(name,7,0);check(addr>0);
        volatile uint64_t *p=(void *)addr;
        check(p[0]==42&&p[512]==17);
        p[0]=88;p[512]=99;
        check(sys(85,(long)name,7,0)==0);
        check(named(name,7,0)==-2);
        check(p[0]==88&&p[512]==99);
        stop(23);
    }
    if(mode==2){
        check(sys(71,1001,0,0)==0);
        check(named(name,7,0)==-13&&sys(85,(long)name,7,0)==-13);
        stop(0);
    }
    check(sys(86,0,0,0)>0&&sys(86,1,0,0)>=0&&sys(86,2,0,0)==0&&sys(86,3,0,0)==-22);
    check(named(name,7,0)==-2&&named("bad/name",8,1)==-22&&named(name,7,5)==-22);
    long addr=named(name,7,2);check(addr>0&&named(name,7,1)==-17);
    volatile uint64_t *p=(void *)addr;p[0]=42;p[512]=17;
    long child=sys(66,(long)path,sizeof path-1,2);check(child>0&&wait(child)==0);
    child=sys(66,(long)path,sizeof path-1,1);check(child>0&&wait(child)==23);
    check(p[0]==88&&p[512]==99&&named(name,7,0)==-2);
    check(sys(43,addr,2,0)==0);
    /* Name lifetime independent of any current mapping. */
    addr=named(name,7,1);check(addr>0);*(volatile uint64_t *)addr=321;
    check(sys(43,addr,1,0)==0);
    addr=named(name,7,0);check(addr>0&&*(volatile uint64_t *)addr==321);
    check(sys(43,addr,1,0)==0);
    /* Leave one name for automatic batch cleanup. */
    long fd=sys(12,(long)file,sizeof file-1,7);check(fd>=0);
    static const char bytes[]="LAZY";
    check(sys(15,fd,(long)bytes,4)==4&&sys(13,fd,0,0)==0);
    long a=sys(83,(long)file,sizeof file-1,0),b=sys(83,(long)file,sizeof file-1,0);
    long c=sys(83,(long)file,sizeof file-1,0),d=sys(83,(long)file,sizeof file-1,0);
    check(a>0&&b>0&&c>0&&d>0&&a!=b&&b!=c&&c!=d);
    check(sys(1,c,1,0)==-14&&sys(43,c,1,0)==0);
    check(sys(1,d,1,0)==-14);
    *(volatile char *)d='D';
    check(*(volatile char *)d=='D'&&*(volatile char *)(d+3)=='Y');
    check(sys(43,d,1,0)==0);
    check(sys(1,a,1,0)==-14&&sys(1,b,1,0)==-14);
    check(sys(19,(long)file,sizeof file-1,0)==0);
    volatile uint8_t *x=(void *)a,*y=(void *)b;
    check(x[0]=='L'&&x[3]=='Y'&&x[4095]==0);
    check(sys(1,a,1,0)=='L');
    check(sys(79,b,1,1)==0);
    child=sys(82,0,0,0);check(child>=0);
    if(!child){
        check(y[0]=='L'&&x[0]=='L');
        x[0]='C';
        check(x[0]=='C'&&y[0]=='L');
        stop(0);
    }
    check(wait(child)==0&&x[0]=='L'&&y[0]=='L');
    check(sys(79,b,1,3)==0);y[0]='B';
    check(x[0]=='L'&&y[0]=='B');
    /* Release both resident snapshot mappings. */
    check(sys(43,a,1,0)==0&&sys(43,b,1,0)==0);
    static const char msg[]="Demand file named memory slab zones PASS\n";
    check(sys(21,(long)msg,sizeof msg-1,0)==sizeof msg-1);
    stop(0);
}
