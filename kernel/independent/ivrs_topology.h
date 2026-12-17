#ifndef GHOST_IVRS_TOPOLOGY_H
#define GHOST_IVRS_TOPOLOGY_H
#include "ivrs.h"
#define IVRS_MAX_UNITS 16u
#define IVRS_PLAN_MAX 128u
/* Diagnostic catalog only. A firmware record is not proof of usable MMIO,
 * interrupt remapping, coherency, or device isolation. */
struct ivrs_controller {uint64_t base;unsigned segment,unit,cap,formats;};
struct ivrs_topology {unsigned count;struct ivrs_controller units[IVRS_MAX_UNITS];};
static inline int ivrs_topology_read(const uint8_t *p,unsigned n,struct ivrs_topology *out){
    struct ivrs_inventory inv;
    if(!out||!ivrs_inventory_scan(p,n,&inv))return 0;
    struct ivrs_topology result={0};
    for(unsigned i=48;i<n;){
        unsigned type=p[i],size=dmar16(p+i+2);
        if(ivrs_header(type)){
            unsigned seg=dmar16(p+i+16),sid=dmar16(p+i+4),k=0;
            for(;k<result.count;k++)if(result.units[k].segment==seg&&result.units[k].unit==sid)break;
            if(k==result.count){
                if(k>=IVRS_MAX_UNITS)return 0;
                result.units[k]=(struct ivrs_controller){dmar64(p+i+8),seg,sid,dmar16(p+i+6),0};
                result.count++;
            }
            result.units[k].formats|=type==0x10?1u:type==0x11?2u:4u;
        }
        i+=size;
    }
    if(result.count!=inv.units)return 0;
    *out=result;return 1;
}
/* Internal helper: caller has validated the table and descriptor bounds.
 * Resolve one descriptor without assuming entries are ordered by precedence.
 * Conflicting same-rank entries, unsupported flags and extended semantics
 * are rejected rather than guessed. A zero rank is an uncovered requester. */
static inline int ivrs_descriptor_route(const uint8_t *p,unsigned size,unsigned sid,
                                        unsigned *rank,unsigned *effective){
    unsigned type=p[0],header=ivrs_header(type),start=0,range=0,alias=0,flags=0;
    unsigned seen[3]={0},targets[3]={0};
    for(unsigned j=header;j<size;){
        unsigned t=p[j],id=dmar16(p+j+1),bytes=ivrs_entry_bytes(p+j,size-j,type);
        if(!bytes)return 0;
        unsigned r=0,target=sid,settings=p[j+3];
        switch(t){
        case 1:if(id)return 0;r=1;break;
        case 2:case 0x42:if(id==sid){r=2;if(t==0x42)target=dmar16(p+j+5);}break;
        case 3:case 0x43:start=id;range=t;flags=settings;alias=t==0x43?dmar16(p+j+5):0;break;
        case 4:
            if(!range)return 0;
            if(sid>=start&&sid<=id){r=2;settings=flags;if(range==0x43)target=alias;}
            range=0;break;
        case 0:case 0x40:case 0x48:case 0xf0:break;
        default:return 0;
        }
        if(r){
            if(settings||(seen[r]&&targets[r]!=target))return 0;
            seen[r]=1;targets[r]=target;
        }
        j+=bytes;
    }
    *rank=seen[2]?2:seen[1]?1:0;
    *effective=*rank?targets[*rank]:sid;
    return 1;
}
/* Stricter diagnostic planner: duplicate firmware formats of a controller
 * must agree on coverage and effective SID; no cross-controller overlap.
 * Reject IVMD until reserved-memory policy is implemented. */
static inline int ivrs_strict_step(const uint8_t *p,unsigned n,const struct ivrs_topology *top,
                                  unsigned seg,unsigned sid,struct ivrs_route *out){
    unsigned checked[IVRS_MAX_UNITS]={0},ranks[IVRS_MAX_UNITS]={0},ids[IVRS_MAX_UNITS]={0};
    for(unsigned i=48;i<n;){
        unsigned size=dmar16(p+i+2);
        if(!ivrs_header(p[i]))return 0;
        if(dmar16(p+i+16)==seg){
            unsigned k=0,r,target,unit=dmar16(p+i+4);
            for(;k<top->count;k++)if(top->units[k].segment==seg&&top->units[k].unit==unit)break;
            if(k==top->count||!ivrs_descriptor_route(p+i,size,sid,&r,&target))return 0;
            if(checked[k]&&((ranks[k]!=0)!=(r!=0)||ids[k]!=target))return 0;
            checked[k]=1;ranks[k]=r;ids[k]=target;
        }
        i+=size;
    }
    unsigned match=IVRS_MAX_UNITS;
    for(unsigned k=0;k<top->count;k++)if(ranks[k]){
        if(match!=IVRS_MAX_UNITS)return 0;
        match=k;
    }
    if(match==IVRS_MAX_UNITS)return 0;
    const struct ivrs_controller *u=&top->units[match];
    *out=(struct ivrs_route){u->base,u->unit,u->segment,ids[match],0,u->cap};
    return 1;
}
static inline int ivrs_strict_resolve(const uint8_t *p,unsigned n,const struct ivrs_topology *top,
                                     unsigned seg,unsigned sid,struct ivrs_route *out){
    unsigned seen[16],current=sid;
    struct ivrs_route first={0},next;
    for(unsigned k=0;k<16;k++){
        for(unsigned j=0;j<k;j++)if(seen[j]==current)return 0;
        seen[k]=current;
        if(!ivrs_strict_step(p,n,top,seg,current,&next))return 0;
        if(!k)first=next;
        else if(next.base!=first.base||next.unit!=first.unit||next.cap!=first.cap)return 0;
        if(next.requester==current){*out=next;return 1;}
        current=next.requester;
    }
    return 0;
}
struct ivrs_endpoint {unsigned segment,sid;};
struct ivrs_assignment {struct ivrs_endpoint endpoint;struct ivrs_route route;unsigned group;};
struct ivrs_plan {unsigned count,groups;struct ivrs_assignment entries[IVRS_PLAN_MAX];};
/* Group only the supplied, enumerated endpoints. This is NOT a complete
 * isolation group inventory (bridges, ACS, unenumerated aliases and IVMD
 * remain outside this model). Outputs are committed only on full success. */
static inline int ivrs_plan_read(const uint8_t *p,unsigned n,const struct ivrs_endpoint *endpoints,
                                 unsigned count,struct ivrs_plan *out){
    if(!endpoints||!out||!count||count>IVRS_PLAN_MAX)return 0;
    struct ivrs_topology top;
    if(!ivrs_topology_read(p,n,&top))return 0;
    struct ivrs_plan result={0};
    for(unsigned i=0;i<count;i++){
        struct ivrs_endpoint e=endpoints[i];
        if(e.segment>65535||e.sid>65535)return 0;
        for(unsigned j=0;j<i;j++)if(result.entries[j].endpoint.segment==e.segment&&result.entries[j].endpoint.sid==e.sid)return 0;
        struct ivrs_route r;
        if(!ivrs_strict_resolve(p,n,&top,e.segment,e.sid,&r))return 0;
        unsigned group=result.groups;
        for(unsigned j=0;j<i;j++)if(ivrs_route_equal(&result.entries[j].route,&r)){group=result.entries[j].group;break;}
        if(group==result.groups)result.groups++;
        result.entries[i]=(struct ivrs_assignment){e,r,group};
    }
    result.count=count;*out=result;return 1;
}
#endif
