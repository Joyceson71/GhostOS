#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "aml_static.h"
static const uint8_t good[]={0x08,'_','C','S','T',0x12,0x08,2,1,0x12,4,1,0x0a,0x12};
static const uint8_t nested[]={0x10,0x13,'_','S','B','_',0x08,'_','C','P','C',0x12,8,2,1,0x12,4,1,0x0a,0x12};
static const uint8_t method[]={0x14,0x08,'_','C','S','T',0,0x5b,0x80}; /* opaque body, never run */
static const uint8_t bad[]={0x08,'_','C','S','T',0x12,0x3f,1,1};
int LLVMFuzzerTestOneInput(const uint8_t *data,size_t size){
    if(size>262144)return 0;
    struct aml_summary s={0};
    if(aml_static_scan(data,(unsigned)size,&s)){
        assert(s.cst+s.pss+s.cpc<=s.names);
        assert(s.names+s.methods<=size);
    }
    return 0;
}
int LLVMFuzzerInitialize(int *argc,char ***argv){
    (void)argc;(void)argv;
    struct aml_summary s={0};
    assert(aml_static_scan(good,sizeof good,&s)&&s.names==1&&s.cst==1);
    assert(aml_static_scan(nested,sizeof nested,&s)&&s.names==1&&s.cpc==1);
    assert(aml_static_scan(method,sizeof method,&s)&&s.methods==1&&!s.cst);
    assert(!aml_static_scan(bad,sizeof bad,&s));
    for(unsigned i=0;i<sizeof good;i++)assert(!aml_static_scan(good,i,&s));
    for(unsigned i=0;i<sizeof nested;i++)assert(!aml_static_scan(nested,i,&s));
    return 0;
}

