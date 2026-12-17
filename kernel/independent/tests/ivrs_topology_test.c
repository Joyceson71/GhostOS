#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ivrs_topology.h"
static void put16(uint8_t *p,unsigned v){p[0]=v;p[1]=v>>8;}
static void seal(uint8_t *p,unsigned n){p[4]=n;p[5]=n>>8;p[6]=n>>16;p[7]=n>>24;p[9]=0;unsigned sum=0;for(unsigned i=0;i<n;i++)sum+=p[i];p[9]=(uint8_t)(0-sum);}
static unsigned unit(uint8_t *p,unsigned type,unsigned segment,unsigned sid,unsigned base,unsigned size){
    unsigned h=ivrs_header(type);p[0]=type;put16(p+2,h+size);put16(p+4,sid);put16(p+6,0x40);
    for(unsigned i=0;i<4;i++)p[8+i]=base>>(8*i);
    put16(p+16,segment);return h;
}
static void select_id(uint8_t *p,unsigned sid){p[0]=2;put16(p+1,sid);}
static void alias_id(uint8_t *p,unsigned sid,unsigned target){p[0]=0x42;put16(p+1,sid);put16(p+5,target);}
int main(void){
    uint8_t p[512]={0};memcpy(p,"IVRS",4);
    unsigned h=unit(p+48,0x10,0,0x102,0xfed80000,20);
    uint8_t *a=p+48+h;
    select_id(a,0x300);alias_id(a+4,0xfffe,0x300);alias_id(a+12,0xffff,0xfffe);
    unsigned off=48+h+20;
    h=unit(p+off,0x11,0,0x102,0xfed80000,20);memcpy(p+off+h,a,20);
    unsigned duplicate=off+h;off+=h+20;
    h=unit(p+off,0x40,1,0x102,0xfedc0000,4);select_id(p+off+h,0xffff);off+=h+4;
    seal(p,off);
    struct ivrs_topology t;
    assert(ivrs_topology_read(p,off,&t)&&t.count==2&&t.units[0].formats==3&&t.units[1].formats==4);
    struct ivrs_endpoint e[]={{0,0x300},{0,0xfffe},{0,0xffff},{1,0xffff}};
    struct ivrs_plan plan={0};
    assert(ivrs_plan_read(p,off,e,4,&plan)&&plan.count==4&&plan.groups==2);
    assert(plan.entries[0].group==plan.entries[2].group&&plan.entries[3].group!=plan.entries[0].group);
    assert(plan.entries[2].route.requester==0x300&&plan.entries[3].route.segment==1);
    struct ivrs_plan old=plan;
    e[3]=e[0];assert(!ivrs_plan_read(p,off,e,4,&plan));assert(!memcmp(&plan,&old,sizeof plan));
    e[3]=(struct ivrs_endpoint){1,0xffff};
    put16(p+duplicate+5,0x301);seal(p,off);assert(!ivrs_plan_read(p,off,e,4,&plan));
    put16(p+duplicate+5,0xfffe); /* restore alias source */
    put16(p+duplicate+9,0x300);seal(p,off);assert(ivrs_plan_read(p,off,e,4,&plan));
    /* Cyclic aliases cannot be a successful assignment. */
    put16(a+9,0xffff);put16(p+duplicate+9,0xffff);seal(p,off);assert(!ivrs_plan_read(p,off,e,4,&plan));
    put16(a+9,0x300);put16(p+duplicate+9,0x300);seal(p,off);
    assert(ivrs_plan_read(p,off,e,4,&plan));
    /* Add a second same-segment controller claiming an existing SID. */
    h=unit(p+off,0x10,0,0x104,0xfee00000,4);select_id(p+off+h,0xffff);off+=h+4;seal(p,off);
    assert(ivrs_topology_read(p,off,&t)&&t.count==3);
    assert(!ivrs_plan_read(p,off,e,4,&plan));
    assert(!ivrs_plan_read(p,off,e,0,&plan)&&!ivrs_plan_read(p,off,e,IVRS_PLAN_MAX+1,&plan));
    /* Independent units in one segment, alias ranges, and a default
     * entry following a stronger explicit mapping. */
    memset(p,0,sizeof p);memcpy(p,"IVRS",4);
    h=unit(p+48,0x10,0,0x10,0xfed80000,16);
    a=p+48+h;select_id(a,0x100);
    a[4]=0x43;put16(a+5,0x200);put16(a+9,0x100);
    a[12]=4;put16(a+13,0x2ff);
    off=48+h+16;
    h=unit(p+off,0x10,0,0x18,0xfedc0000,4);
    select_id(p+off+h,0x300);off+=h+4;seal(p,off);
    struct ivrs_endpoint ranges[]={{0,0x100},{0,0x200},{0,0x2ff},{0,0x300}};
    assert(ivrs_plan_read(p,off,ranges,4,&plan)&&plan.groups==2);
    assert(plan.entries[1].route.requester==0x100&&plan.entries[2].group==plan.entries[0].group);
    assert(plan.entries[3].route.unit==0x18);
    a[7]=1;seal(p,off);assert(!ivrs_plan_read(p,off,ranges,4,&plan));
    memset(p,0,sizeof p);memcpy(p,"IVRS",4);
    h=unit(p+48,0x10,0,0x10,0xfed80000,16);a=p+48+h;
    alias_id(a,0x200,0x100);select_id(a+8,0x100);a[12]=1;
    off=48+h+16;seal(p,off);
    assert(ivrs_plan_read(p,off,ranges,4,&plan)&&plan.groups==3);
    assert(plan.entries[1].route.requester==0x100);
    puts("IVRS full-width requester IDs, multi-unit catalog, alias groups and ambiguity rejection PASS");
}
