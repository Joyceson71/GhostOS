#ifndef GHOST_IVRS_H
#define GHOST_IVRS_H
#include <stdint.h>
#include "dmar.h"
struct ivrs_unit {uint64_t base;unsigned sid,cap;};
static inline int ivrs_single(const uint8_t *p,unsigned n,unsigned sid,struct ivrs_unit *out){
    if(!p||!out||n<76||n>262144||p[0]!='I'||p[1]!='V'||p[2]!='R'||p[3]!='S')return 0;
    unsigned len=0,sum=0;
    for(unsigned i=0;i<4;i++)len|=(unsigned)p[4+i]<<(8*i);
    if(len!=n)return 0;
    for(unsigned i=0;i<n;i++)sum+=p[i];
    if(sum&255)return 0;
    struct ivrs_unit unit={0};unsigned seen=0,coverage=0;
    for(unsigned i=48;i<n;){
        if(n-i<24)return 0;
        unsigned type=p[i],header=type==0x10?24:type==0x11?40:0;
        unsigned size=dmar16(p+i+2);
        if(!header||size<header||size>n-i||dmar16(p+i+16)||(size-header)%4)return 0;
        unsigned bit=type==0x10?1:2;
        if(seen&bit)return 0;
        struct ivrs_unit u={dmar64(p+i+8),dmar16(p+i+4),dmar16(p+i+6)};
        if(u.base<0x40000000ULL||u.base>0xffffc000ULL||(u.base&0x3fff)||u.sid>255||u.cap<0x40||u.cap>0xf8||(u.cap&3))return 0;
        if(seen&&(unit.base!=u.base||unit.sid!=u.sid||unit.cap!=u.cap))return 0;
        unit=u;
        if(type==0x11&&(p[i+20]&1))return 0;
        unsigned covered=0,entries=0;
        for(unsigned j=i+header;j<i+size;j+=4){
            unsigned t=p[j],id=dmar16(p+j+1);
            /* Only direct bus-zero endpoints or all-device entry; no
             * aliasing, ranges, special interrupt routes or IVMD. */
            if(p[j+3]||id>255||(t!=1&&t!=2)||(t==1&&id))return 0;
            entries++;if(t==1||id==sid)covered=1;
        }
        if(!entries)return 0;
        if(seen&&covered!=coverage)return 0;
        coverage=covered;seen|=bit;i+=size;
    }
    if(!seen||(!coverage&&sid!=65536))return 0;
    *out=unit;return 1;
}
#endif
