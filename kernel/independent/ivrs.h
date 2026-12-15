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
struct ivrs_inventory {unsigned units,descriptors,selects,ranges,aliases,special,ivmd,hids;};
static inline unsigned ivrs_header(unsigned type){return type==0x10?24:(type==0x11||type==0x40)?40:0;}
/* Type F0 variable ACPI HID record: 22 fixed bytes plus UID bytes.
 * Inventory only: never use the HID record as a PCI device route. */
static inline unsigned ivrs_entry_bytes(const uint8_t *p,unsigned remain,unsigned format){
    if(remain<4)return 0;
    unsigned t=p[0];
    if(t==0xf0){
        if(format!=0x40||remain<22||p[20]>2)return 0;
        unsigned uid=p[21];
        if((p[20]==0&&uid)||(p[20]==1&&uid!=4)||(p[20]==2&&!uid)||uid>remain-22)return 0;
        return 22+uid;
    }
    unsigned bytes=4u<<(t>>6);
    return bytes<=remain?bytes:0;
}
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
        unsigned header=ivrs_header(t);
        if(!header||size<header||(t!=0x40&&(size-header)%4))return 0;
        unsigned sid=dmar16(p+i+4),cap=dmar16(p+i+6),seg=dmar16(p+i+16),format=t==0x10?1:t==0x11?2:4;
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
        unsigned open=0,start=0,variable=0;
        for(unsigned j=i+header;j<i+size;){
            unsigned bytes=ivrs_entry_bytes(p+j,i+size-j,t);
            if(!bytes)return 0;
            unsigned type=p[j],id=dmar16(p+j+1);
            if(type==0xf0){if(open)return 0;variable=1;v.hids++;j+=bytes;continue;}
            if(variable)return 0;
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
/* Conservative, read-only requester lookup. No programming of device
 * tables is authorized by this result. Reject conflicting descriptors,
 * nonzero settings on a matching route, unsupported entries and loops. */
struct ivrs_route {uint64_t base;unsigned unit,segment,requester,settings,cap;};
static inline int ivrs_route_equal(const struct ivrs_route *a,const struct ivrs_route *b){
    return a->base==b->base&&a->unit==b->unit&&a->segment==b->segment&&
           a->requester==b->requester&&a->settings==b->settings&&a->cap==b->cap;
}
static inline int ivrs_route_one(const uint8_t *p,unsigned n,unsigned seg,unsigned sid,struct ivrs_route *out){
    struct ivrs_inventory inv;
    if(!out||sid>65535||seg>65535||!ivrs_inventory_scan(p,n,&inv)||inv.ivmd)return 0;
    struct ivrs_route best={0};unsigned score=0;
    /* A default/all entry is weaker than an explicit select or range.
     * Duplicate matching IVHD formats must agree. */
    for(unsigned i=48;i<n;){
        unsigned type=p[i],size=dmar16(p+i+2),header=ivrs_header(type);
        unsigned segment=dmar16(p+i+16);
        if(segment!=seg){i+=size;continue;}
        struct ivrs_route candidate={dmar64(p+i+8),dmar16(p+i+4),segment,sid,0,dmar16(p+i+6)};
        unsigned rank=0,start=0,range_type=0,alias=0,settings=0;
        for(unsigned j=i+header;j<i+size;){
            unsigned t=p[j],id=dmar16(p+j+1),bytes=ivrs_entry_bytes(p+j,i+size-j,type);
            if(!bytes)return 0;
            if(t==0xf0){j+=bytes;continue;}
            unsigned r=0,target=sid,flags=p[j+3];
            if(t==1)r=1;
            else if(t==2||t==0x42){if(id==sid){r=2;if(t==0x42)target=dmar16(p+j+5);}}
            else if(t==3||t==0x43){start=id;range_type=t;settings=flags;alias=t==0x43?dmar16(p+j+5):0;}
            else if(t==4){
                if(!range_type)return 0;
                if(sid>=start&&sid<=id){r=2;flags=settings;if(range_type==0x43)target=alias;}
                range_type=0;
            }else if(t==0x46||t==0x47){
                /* Extended settings require semantics not implemented. */
                return 0;
            }else if(t!=0&&t!=0x40&&t!=0x48)return 0;
            if(r){
                if(flags)return 0;
                if(r==rank&&(candidate.requester!=target||candidate.settings!=flags))return 0;
                if(r>rank){rank=r;candidate.requester=target;candidate.settings=flags;}
            }
            j+=bytes;
        }
        if(rank){
            if(rank==score&&!ivrs_route_equal(&best,&candidate))return 0;
            if(rank>score){score=rank;best=candidate;}
        }
        i+=size;
    }
    if(!score)return 0;
    *out=best;return 1;
}
static inline int ivrs_route_resolve(const uint8_t *p,unsigned n,unsigned seg,unsigned sid,struct ivrs_route *out){
    if(!out)return 0;
    struct ivrs_route first,next;
    if(!ivrs_route_one(p,n,seg,sid,&first))return 0;
    unsigned seen[16],count=0,current=sid;
    for(;;){
        if(count==16)return 0;
        for(unsigned i=0;i<count;i++)if(seen[i]==current)return 0;
        seen[count++]=current;
        if(!ivrs_route_one(p,n,seg,current,&next)||next.base!=first.base||next.unit!=first.unit)return 0;
        if(next.requester==current){first.requester=current;*out=first;return 1;}
        current=next.requester;
    }
}
#endif
