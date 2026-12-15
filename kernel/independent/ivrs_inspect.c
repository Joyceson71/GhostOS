/* Host-only inspection tool. Never programs hardware. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "ivrs.h"
int main(int argc,char **argv){
    if(argc<2)return 2;
    FILE *f=fopen(argv[1],"rb");if(!f){perror("IVRS");return 2;}
    static uint8_t b[262145];
    size_t n=fread(b,1,sizeof b,f);int bad=ferror(f);fclose(f);
    struct ivrs_inventory v;
    if(bad||n>262144||!ivrs_inventory_scan(b,(unsigned)n,&v)){
        fputs("Unsupported or malformed IVRS\n",stderr);return 1;
    }
    printf("units=%u descriptors=%u ranges=%u aliases=%u special=%u IVMD=%u HID=%u\n",
           v.units,v.descriptors,v.ranges,v.aliases,v.special,v.ivmd,v.hids);
    int result=0;
    for(int i=2;i<argc;i++){
        char *end;unsigned long sid=strtoul(argv[i],&end,0);
        if(!*argv[i]||*end||sid>65535)return 2;
        struct ivrs_route r;
        if(!ivrs_route_resolve(b,(unsigned)n,0,(unsigned)sid,&r)){
            printf("requester %04lx: unavailable or ambiguous\n",sid);result=1;continue;
        }
        printf("requester %04lx: unit %04x effective %04x MMIO %llx\n",
               sid,r.unit,r.requester,(unsigned long long)r.base);
    }
    puts("Diagnostic only; no hardware writes or activation.");
    return result;
}
