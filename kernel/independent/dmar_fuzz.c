#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "dmar.h"
static void checksum(uint8_t *p,unsigned n){
    p[4]=n&255;p[5]=n>>8;p[6]=p[7]=p[9]=0;
    unsigned sum=0;for(unsigned i=0;i<n;i++)sum+=p[i];p[9]=(uint8_t)(0-sum);
}
int LLVMFuzzerTestOneInput(const uint8_t *p,size_t n){
    if(n>262144)return 0;
    uint64_t base=dmar_single(p,(unsigned)n,65536);
    if(base){assert(base>=0x40000000ULL&&base<0x100000000ULL&&!(base&4095));}
    if(n>2){uint64_t match=dmar_single(p,(unsigned)n,(unsigned)p[0]<<8|p[1]);assert(!match||match==base);}
    return 0;
}
int LLVMFuzzerInitialize(int *argc,char ***argv){
    (void)argc;(void)argv;
    uint8_t p[96]={0};memcpy(p,"DMAR",4);p[36]=47;p[50]=16;p[52]=1;p[58]=0xd9;p[59]=0xfe;
    checksum(p,64);assert(dmar_single(p,64,16)==0xfed90000ULL);
    for(unsigned n=0;n<64;n++)assert(!dmar_single(p,n,65536));
    p[52]=0;checksum(p,64);assert(!dmar_single(p,64,16));
    p[50]=24;p[64]=1;p[65]=8;p[70]=2;checksum(p,72);
    assert(dmar_single(p,72,16)==0xfed90000ULL);assert(!dmar_single(p,72,17));
    p[65]=7;checksum(p,72);assert(!dmar_single(p,72,65536));
    p[65]=8;p[70]=32;checksum(p,72);assert(!dmar_single(p,72,65536));
    p[70]=2;p[72]=1;p[74]=24;checksum(p,96);assert(!dmar_single(p,96,65536));
    checksum(p,72);p[9]^=1;assert(!dmar_single(p,72,65536));
    return 0;
}
