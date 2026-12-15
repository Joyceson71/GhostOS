#ifndef GHOST_DMAR_H
#define GHOST_DMAR_H
#include <stdint.h>
/* Deliberately restricted firmware topology: a single segment-0
 * DRHD, no reserved-region or additional remapping units.
 * The caller has validated ACPI memory bounds; recheck table structure. */
static inline unsigned dmar16(const uint8_t *p){return p[0]|((unsigned)p[1]<<8);}
static inline uint64_t dmar64(const uint8_t *p){
    uint64_t v=0;for(unsigned i=0;i<8;i++)v|=(uint64_t)p[i]<<(8*i);return v;
}
static inline uint64_t dmar_single(const uint8_t *p,unsigned n,unsigned sid){
    if(!p||n<64||n>262144||p[0]!='D'||p[1]!='M'||p[2]!='A'||p[3]!='R')return 0;
    unsigned length=0,sum=0;
    for(unsigned i=0;i<4;i++)length|=(unsigned)p[4+i]<<(8*i);
    if(length!=n||p[36]<31||p[36]>51)return 0;
    for(unsigned i=0;i<n;i++)sum+=p[i];
    if(sum&255)return 0;
    uint64_t base=0;unsigned covered=0;
    for(unsigned i=48;i<n;){
        if(n-i<16)return 0;
        unsigned type=dmar16(p+i),len=dmar16(p+i+2);
        if(type||len<16||len>n-i||base||p[i+4]>1||p[i+5]||dmar16(p+i+6))return 0;
        covered=p[i+4]&1;
        base=dmar64(p+i+8);
        if(base<0x40000000ULL||base>=0x100000000ULL||(base&4095))return 0;
        /* Device scope entries are length-delimited PCI paths. We do
         * not use them for routing: the unit must include all devices. */
        for(unsigned j=i+16;j<i+len;){
            unsigned remaining=i+len-j;
            if(remaining<8)return 0;
            unsigned size=p[j+1];
            if(!p[j]||p[j]>5||size<8||size>remaining||(size-6)%2)return 0;
            for(unsigned k=j+6;k<j+size;k+=2)if(p[k]>31||p[k+1]>7)return 0;
            if(p[j]==1&&size==8&&sid==((unsigned)p[j+5]<<8|p[j+6]<<3|p[j+7]))covered=1;
            j+=size;
        }
        i+=len;
    }
    return sid==65536||covered?base:0;
}
#endif

