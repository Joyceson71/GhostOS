/* Host-only controller and requester group inventory. Never programs hardware. */
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <stdint.h>
#include "ivrs_topology.h"
static int parse_id(const char *s,char **end,unsigned *out){
    if(!s||!*s||*s=='-'||*s=='+')return 0;
    errno=0;unsigned long v=strtoul(s,end,0);
    if(errno||*end==s||v>65535)return 0;
    *out=(unsigned)v;return 1;
}
int main(int argc,char **argv){
    if(argc<3||argc-2>(int)IVRS_PLAN_MAX){
        fputs("Usage: ivrs-plan TABLE SEGMENT:REQUESTER [SEGMENT:REQUESTER ...]\n",stderr);return 2;
    }
    struct ivrs_endpoint endpoints[IVRS_PLAN_MAX];
    for(int i=2;i<argc;i++){
        char *end;unsigned seg,sid;
        if(!parse_id(argv[i],&end,&seg)||*end!=':'||
           !parse_id(end+1,&end,&sid)||*end)return 2;
        endpoints[i-2]=(struct ivrs_endpoint){seg,sid};
    }
    FILE *f=fopen(argv[1],"rb");if(!f){perror("IVRS");return 2;}
    static uint8_t bytes[262145];
    size_t n=fread(bytes,1,sizeof bytes,f);int bad=ferror(f);fclose(f);
    struct ivrs_topology t;
    if(bad||n>262144||!ivrs_topology_read(bytes,(unsigned)n,&t)){
        fputs("Malformed or unsupported IVRS\n",stderr);return 1;
    }
    printf("Controllers: %u\n",t.count);
    for(unsigned i=0;i<t.count;i++){
        struct ivrs_controller *u=&t.units[i];
        printf("segment=%04x unit=%04x formats=%x\n",u->segment,u->unit,u->formats);
    }
    struct ivrs_plan plan;
    if(!ivrs_plan_read(bytes,(unsigned)n,endpoints,(unsigned)argc-2,&plan)){
        fputs("No unambiguous assignment for supplied endpoints\n",stderr);return 1;
    }
    printf("Supplied endpoints: %u; effective requester groups: %u\n",plan.count,plan.groups);
    for(unsigned i=0;i<plan.count;i++){
        struct ivrs_assignment *a=&plan.entries[i];
        printf("%04x:%04x controller=%04x effective=%04x group=%u\n",
            a->endpoint.segment,a->endpoint.sid,a->route.unit,a->route.requester,a->group);
    }
    puts("Read-only diagnostic; not an isolation guarantee or hardware activation policy.");
    return 0;
}
