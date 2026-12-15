#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "ivrs.h"
static void seal(uint8_t *p,unsigned n){
    p[4]=n&255;p[5]=(n>>8)&255;p[6]=n>>16;p[7]=n>>24;p[9]=0;
    unsigned sum=0;for(unsigned i=0;i<n;i++)sum+=p[i];p[9]=(uint8_t)(0-sum);
}
static void unit(uint8_t *p,unsigned type,unsigned id){
    unsigned header=type==0x10?24:40;
    p[0]=type;p[2]=header+4;p[4]=0x18;p[6]=0x40;p[10]=0xd8;p[11]=0xfe;
    p[header]=2;p[header+1]=id;
}
int LLVMFuzzerTestOneInput(const uint8_t *p,size_t n){
    if(n<48||n>4096)return 0;
    struct ivrs_unit u={0},v={0};
    int valid=ivrs_single(p,(unsigned)n,65536,&u);
    if(ivrs_single(p,(unsigned)n,p[0],&v)){assert(valid);assert(u.base==v.base&&u.sid==v.sid&&u.cap==v.cap);}
    if(valid)assert(u.base>=0x40000000ULL&&u.base<=0xffffc000ULL&&!(u.base&0x3fff)&&u.sid<256);
    /* Repair checksum on a copy so mutations exercise record parsing. */
    uint8_t buf[4096];memcpy(buf,p,n);seal(buf,(unsigned)n);
    (void)ivrs_single(buf,(unsigned)n,16,&v);
    return 0;
}
int LLVMFuzzerInitialize(int *argc,char ***argv){
    (void)argc;(void)argv;
    uint8_t p[128]={0};memcpy(p,"IVRS",4);
    unit(p+48,0x10,16);seal(p,76);
    struct ivrs_unit u={0};
    assert(ivrs_single(p,76,16,&u)&&u.base==0xfed80000ULL);
    assert(!ivrs_single(p,76,17,&u));
    for(unsigned i=0;i<76;i++)assert(!ivrs_single(p,i,16,&u));
    unit(p+76,0x11,16);seal(p,120);assert(ivrs_single(p,120,16,&u));
    p[117]=17;seal(p,120);assert(!ivrs_single(p,120,16,&u));p[117]=16;
    p[96]=1;seal(p,120);assert(!ivrs_single(p,120,16,&u));p[96]=0;
    p[72]=0x42;seal(p,120);assert(!ivrs_single(p,120,16,&u));
    p[72]=2;p[50]=23;seal(p,120);assert(!ivrs_single(p,120,16,&u));
    p[50]=28;p[76]=0x20;seal(p,120);assert(!ivrs_single(p,120,16,&u));
    p[72]=1;p[73]=0;seal(p,76);assert(ivrs_single(p,76,255,&u));
    p[9]^=1;assert(!ivrs_single(p,76,16,&u));
    return 0;
}

