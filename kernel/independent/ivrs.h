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
/* Read-only structural inventory, NOT a routing or activation policy.
 * Counts descriptor records (including duplicate IVHD formats).
 * The strict ivrs_single() activation gate remains unchanged. */
struct ivrs_inventory {unsigned units,descriptors,selects,ranges,aliases,special,ivmd;};
static inline int ivrs_inventory_scan(const uint8_t *p,unsigned n,struct ivrs_inventory *out){
    if(!p||!out||n<72||n>262144||p[0]!='I'||p[1]!='V'||p[2]!='R'||p[3]!='S')return 0;
    unsigned len=0,sum=0;
    for(unsigned i=0;i<4;i++)len|=(unsigned)p[4+i]<<(8*i);
    if(len!=n)return 0;
    for(unsigned i=0;i<n;i++)sum+=p[i];
    if(sum&255)return 0;
    struct ivrs_inventory v={0};
    struct {uint64_t base;unsigned sid,seg,cap,formats;} units[16];
    for(unsigned i=48;i<n;){
        if(n-i<4)return 0;
        unsigned t=p[i],size=dmar16(p+i+2);
        if(size<4||size>n-i)return 0;
        if(t>=0x20&&t<=0x22){
            if(size!=32)return 0;
            v.ivmd++;i+=size;continue;
        }
        unsigned header=t==0x10?24:t==0x11?40:0;
        if(!header||size<header||(size-header)%4)return 0;
        unsigned sid=dmar16(p+i+4),cap=dmar16(p+i+6),seg=dmar16(p+i+16),format=t==0x10?1:2;
        uint64_t base=dmar64(p+i+8);
        if(!base||(base&0x3fff)||cap<0x40||cap>0xf8||(cap&3))return 0;
        unsigned k=0;
        for(;k<v.units;k++){
            if(units[k].seg==seg&&units[k].sid==sid)break;
            if(units[k].base==base)return 0;
        }
        if(k==v.units){
            if(k==16)return 0;
            units[k].base=base;units[k].sid=sid;units[k].seg=seg;units[k].cap=cap;units[k].formats=0;v.units++;
        }
        if(units[k].base!=base||units[k].cap!=cap||(units[k].formats&format))return 0;
        units[k].formats|=format;v.descriptors++;
        unsigned open=0,start=0;
        for(unsigned j=i+header;j<i+size;){
            unsigned type=p[j],id=dmar16(p+j+1),bytes=type<0x40?4:8;
            if(bytes>i+size-j)return 0;
            if(type==0||type==0x40){j+=bytes;continue;}
            if(type==4){if(!open||id<start)return 0;open=0;v.ranges++;}
            else{
                if(open)return 0;
                switch(type){
                case 1:case 2:case 0x46:v.selects++;break;
                case 3:case 0x47:open=1;start=id;break;
                case 0x42:v.aliases++;break;
                case 0x43:v.aliases++;open=1;start=id;break;
                case 0x48:v.special++;break;
                default:return 0;
                }
            }
            j+=bytes;
        }
        if(open)return 0;
        i+=size;
    }
    if(!v.units)return 0;
    *out=v;return 1;
}
#endif
