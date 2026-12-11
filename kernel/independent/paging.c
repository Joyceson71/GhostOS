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

/* A distinct CR3 with shared supervisor-only kernel mappings and a
 * two-page user region. No user access to the identity-map aliases. */
static uint64_t user_pml4[ENTRIES] __attribute__((aligned(4096)));
static uint64_t user_pdpt[ENTRIES] __attribute__((aligned(4096)));
static uint64_t user_pd[ENTRIES] __attribute__((aligned(4096)));
static uint64_t user_pt[ENTRIES] __attribute__((aligned(4096)));
int paging_user_enter(uintptr_t code,uintptr_t stack) {
    uintptr_t active;
    __asm__ volatile("mov %%cr3,%0":"=r"(active));
    if(active!=(uintptr_t)pml4||code==stack||code<0x1000000||stack<0x1000000||
       code>=0x40000000||stack>=0x40000000||((code|stack)&(PAGE-1)))return 0;
    for(unsigned i=0;i<ENTRIES;i++)user_pml4[i]=user_pdpt[i]=user_pd[i]=user_pt[i]=0;
    user_pml4[0]=(uintptr_t)user_pdpt|PRESENT|WRITE|4;
    user_pdpt[0]=(uintptr_t)pd|PRESENT|WRITE; /* U/S clear */
    user_pdpt[1]=(uintptr_t)user_pd|PRESENT|WRITE|4;
    user_pd[0]=(uintptr_t)user_pt|PRESENT|WRITE|4;
    user_pt[0]=code|PRESENT|4;
    user_pt[2]=stack|PRESENT|WRITE|4|NX;
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)user_pml4):"memory");
    return 1;
}
void paging_user_leave(void) {
    __asm__ volatile("mov %0,%%cr3"::"r"((uintptr_t)pml4):"memory");
    for(unsigned i=0;i<ENTRIES;i++)user_pml4[i]=user_pdpt[i]=user_pd[i]=user_pt[i]=0;
}
