#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "ivrs.h"
#include "ivrs_topology.h"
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
    struct ivrs_inventory inventory;
    if(ivrs_inventory_scan(buf,(unsigned)n,&inventory))assert(inventory.units&&inventory.units<=16&&inventory.descriptors>=inventory.units);
    struct ivrs_route route;
    if(ivrs_route_resolve(buf,(unsigned)n,0,16,&route))assert(route.base&&route.segment==0&&route.requester<65536);
    struct ivrs_topology topology;
    if(ivrs_topology_read(buf,(unsigned)n,&topology)){
        assert(topology.count>0&&topology.count<=IVRS_MAX_UNITS);
        struct ivrs_endpoint e={0,16};struct ivrs_plan plan;
        if(ivrs_plan_read(buf,(unsigned)n,&e,1,&plan)){
            assert(plan.count==1&&plan.groups==1&&plan.entries[0].route.segment==0);
            assert(plan.entries[0].route.requester<=65535);
        }
    }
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
    uint8_t q[128]={0};memcpy(q,"IVRS",4);
    unit(q+48,0x10,16);q[50]=40;
    q[72]=0x43;q[73]=0x20;q[77]=0x10;
    q[80]=4;q[81]=0x2f;
    q[84]=2;q[85]=0x10;
    unit(q+88,0x10,32);q[92]=0x20;q[98]=0xdc;
    seal(q,116);
    struct ivrs_inventory info;
    assert(ivrs_inventory_scan(q,116,&info)&&info.units==2&&info.ranges==1&&info.aliases==1);
    assert(!ivrs_single(q,116,16,&u));
    struct ivrs_route r;
    assert(ivrs_route_resolve(q,116,0,0x25,&r)&&r.requester==16&&r.unit==0x18);
    assert(ivrs_route_resolve(q,116,0,32,&r)==0); /* ambiguous overlapping routes */
    q[117]=0;
    q[113]=0x40;seal(q,116);
    assert(ivrs_route_resolve(q,116,0,0x40,&r)&&r.unit==0x20&&r.base==0xfedc0000ULL);
    assert(!ivrs_route_resolve(q,116,0,0x99,&r));
    q[77]=0x99;seal(q,116);assert(!ivrs_route_resolve(q,116,0,0x25,&r));q[77]=16;
    q[80]=2;seal(q,116);assert(!ivrs_inventory_scan(q,116,&info));
    q[80]=4;q[81]=0x1f;seal(q,116);assert(!ivrs_inventory_scan(q,116,&info));
    /* Synthetic mixed IVHD formats, with the variable HID entry
     * layout seen on AMD mobile firmware. No vendor table copied. */
    uint8_t mixed[256]={0};memcpy(mixed,"IVRS",4);
    unit(mixed+48,0x10,16);
    unit(mixed+76,0x11,16);
    unit(mixed+120,0x40,16);
    mixed[122]=75; /* 40 header + select 4 + HID 22 + 9 UID */
    mixed[164]=0xf0;mixed[165]=0xa5;mixed[167]=0x40;
    memcpy(mixed+168,"TEST0001",8);
    mixed[184]=2;mixed[185]=9;
    memcpy(mixed+186,"TEST_UID0",9);
    seal(mixed,195);
    assert(ivrs_inventory_scan(mixed,195,&info)&&info.units==1&&info.descriptors==3&&info.hids==1);
    assert(ivrs_route_resolve(mixed,195,0,16,&r)&&r.requester==16);
    assert(!ivrs_route_resolve(mixed,195,0,0xa5,&r));
    assert(!ivrs_single(mixed,195,16,&u));
    mixed[185]=10;seal(mixed,195);assert(!ivrs_inventory_scan(mixed,195,&info));
    mixed[185]=9;mixed[184]=3;seal(mixed,195);assert(!ivrs_inventory_scan(mixed,195,&info));
    mixed[184]=2;mixed[122]=74;seal(mixed,194);assert(!ivrs_inventory_scan(mixed,194,&info));
    mixed[122]=75;seal(mixed,195);
    mixed[161]=17;seal(mixed,195);
    /* Diagnostic route remains bounded: a nonmatching format is not
     * sufficient for physical activation. */
    assert(!ivrs_single(mixed,195,16,&u));
    return 0;
}

