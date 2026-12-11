#include "paging.h"

#define PAGE 4096ULL
#define PRESENT 1ULL
#define WRITE 2ULL
#define HUGE 128ULL
#define NX (1ULL<<63)
#define LOW_TABLES 8
#define ENTRIES 512
static uint64_t pml4[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pdpt[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t pt[LOW_TABLES][ENTRIES] __attribute__((aligned(4096)));
extern char __text_start[],__text_end[],__ro_start[],__ro_end[],__image_end[];

int paging_protect(void) {
    uint32_t a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"0"(0x80000001u),"2"(0));
    if(!(d&(1u<<20)))return 0; /* Require hardware NX support. */
    uintptr_t ts=(uintptr_t)__text_start,te=(uintptr_t)__text_end;
    uintptr_t rs=(uintptr_t)__ro_start,re=(uintptr_t)__ro_end;
    if((ts|te|rs|re)&(PAGE-1)||ts<0x100000||ts>=te||te>rs||rs>=re||
       re>(uintptr_t)__image_end||(uintptr_t)__image_end>LOW_TABLES*ENTRIES*PAGE)return 0;
    pml4[0]=(uintptr_t)pdpt|PRESENT|WRITE;
    pdpt[0]=(uintptr_t)pd|PRESENT|WRITE;
    for(unsigned i=0;i<ENTRIES;i++){
        if(i>=LOW_TABLES){
            pd[i]=(uint64_t)i*ENTRIES*PAGE|PRESENT|WRITE|HUGE|NX;
            continue;
        }
        pd[i]=(uintptr_t)pt[i]|PRESENT|WRITE;
        for(unsigned j=0;j<ENTRIES;j++){
            uintptr_t addr=((uintptr_t)i*ENTRIES+j)*PAGE;
            if(!addr){pt[i][j]=0;continue;}
            uint64_t flags=PRESENT|WRITE|NX;
            if(addr>=ts&&addr<te)flags=PRESENT;
            else if((addr>=rs&&addr<re)||(addr>=0x100000&&addr<ts))flags=PRESENT|NX;
            pt[i][j]=addr|flags;
        }
    }
    uint32_t lo,hi;
    __asm__ volatile("rdmsr":"=a"(lo),"=d"(hi):"c"(0xc0000080u));
    lo|=1u<<11;
    __asm__ volatile("wrmsr"::"a"(lo),"d"(hi),"c"(0xc0000080u):"memory");
    uintptr_t cr0,cr3;
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    cr0|=1ULL<<16;
    __asm__ volatile("mov %0,%%cr0"::"r"(cr0):"memory");
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    __asm__ volatile("mov %%cr3,%0":"=r"(cr3));
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("rdmsr":"=a"(lo),"=d"(hi):"c"(0xc0000080u));
    return cr3==(uintptr_t)pml4&&(cr0&(1ULL<<16))&&(lo&(1u<<11));
}
