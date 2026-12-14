#ifndef GHOST_AML_STATIC_H
#define GHOST_AML_STATIC_H
#include <stdint.h>
/* A deliberately small AML literal decoder. It validates term boundaries,
 * never evaluates methods, never accesses operation regions, never
 * resolves namespace references, and rejects unsupported syntax.
 * The result is a diagnostic count, not a hardware configuration. */
struct aml_summary {unsigned names,cst,pss,cpc,methods;};
struct aml_cursor {const uint8_t *p,*end;unsigned budget;};
static int aml_byte(struct aml_cursor *c,unsigned *v){
    if(c->p==c->end||!c->budget)return 0;
    --c->budget;*v=*c->p++;return 1;
}
static int aml_pkg(struct aml_cursor *c,const uint8_t **end){
    const uint8_t *start=c->p;unsigned lead,n,v;
    if(!aml_byte(c,&lead))return 0;
    unsigned follow=lead>>6;n=follow?lead&15u:lead&63u;
    if(follow&&(lead&0x30u))return 0;
    for(unsigned i=0;i<follow;i++){
        if(!aml_byte(c,&v))return 0;
        n|=v<<(4+8*i);
    }
    if(n<(unsigned)(c->p-start)||n>(unsigned)(c->end-start))return 0;
    *end=start+n;return 1;
}
static int aml_seg(struct aml_cursor *c,uint32_t *name){
    unsigned ch;*name=0;
    for(unsigned i=0;i<4;i++){
        if(!aml_byte(c,&ch)||!(ch=='_'||(ch>='A'&&ch<='Z')||(i&&ch>='0'&&ch<='9')))return 0;
        *name=(*name<<8)|ch;
    }
    return 1;
}
static int aml_name(struct aml_cursor *c,uint32_t *last){
    unsigned n=1,v;
    if(c->p==c->end)return 0;
    if(*c->p=='\\'){if(!aml_byte(c,&v))return 0;}
    else while(c->p<c->end&&*c->p=='^')if(!aml_byte(c,&v))return 0;
    if(c->p==c->end)return 0;
    if(*c->p==0x2e){if(!aml_byte(c,&v))return 0;n=2;}
    else if(*c->p==0x2f){if(!aml_byte(c,&v)||!aml_byte(c,&n)||!n||n>32)return 0;}
    for(unsigned i=0;i<n;i++)if(!aml_seg(c,last))return 0;
    return 1;
}
static int aml_int(struct aml_cursor *c,uint64_t *value){
    unsigned op,n,v;if(!aml_byte(c,&op))return 0;
    if(op<=1||op==0xff){*value=op==0xff?UINT64_MAX:op;return 1;}
    n=op==0x0a?1:op==0x0b?2:op==0x0c?4:op==0x0e?8:0;
    if(!n)return 0;
    *value=0;
    for(unsigned i=0;i<n;i++){if(!aml_byte(c,&v))return 0;*value|=(uint64_t)v<<(8*i);}
    return 1;
}
static int aml_skip(struct aml_cursor *c,const uint8_t *end){
    unsigned n=(unsigned)(end-c->p);
    if(end<c->p||end>c->end||n>c->budget)return 0;
    c->p=end;c->budget-=n;return 1;
}
static int aml_data(struct aml_cursor *c,unsigned depth,unsigned *package){
    if(depth>8||c->p==c->end)return 0;
    *package=0;unsigned op=*c->p,v;uint64_t size;
    if(op==0||op==1||op==0xff||op==0x0a||op==0x0b||op==0x0c||op==0x0e)return aml_int(c,&size);
    if(!aml_byte(c,&op))return 0;
    if(op==0x0d){
        do{if(!aml_byte(c,&v))return 0;}while(v);
        return 1;
    }
    if(op!=0x11&&op!=0x12)return 0;
    const uint8_t *end,*outer=c->end;
    if(!aml_pkg(c,&end))return 0;
    c->end=end;
    if(op==0x11){
        /* Static BufferSize followed by optional initializer bytes. */
        if(!aml_int(c,&size)||size>65536||size<(uint64_t)(end-c->p)||!aml_skip(c,end))return 0;
    }else{
        unsigned count,ignored;
        if(!aml_byte(c,&count)||count>64)return 0;
        for(unsigned i=0;i<count;i++)if(!aml_data(c,depth+1,&ignored))return 0;
        *package=1;
    }
    if(c->p!=end)return 0;
    c->end=outer;return 1;
}
static int aml_terms(struct aml_cursor *c,struct aml_summary *s,unsigned depth){
    if(depth>8)return 0;
    while(c->p<c->end){
        unsigned op,v,kind;uint32_t name;
        if(!aml_byte(c,&op))return 0;
        if(op==0x08){
            if(!aml_name(c,&name)||!aml_data(c,0,&kind))return 0;
            s->names++;
            if(kind){
                s->cst+=name==UINT32_C(0x5f435354);
                s->pss+=name==UINT32_C(0x5f505353);
                s->cpc+=name==UINT32_C(0x5f435043);
            }
            continue;
        }
        if(op==0xa3)continue; /* Noop */
        if(op==0x5b){
            if(!aml_byte(c,&v)||(v!=0x82&&v!=0x83))return 0;
            op=v==0x82?0x82:0x83;
        }else if(op!=0x10&&op!=0x14)return 0;
        const uint8_t *end,*outer=c->end;
        if(!aml_pkg(c,&end))return 0;
        c->end=end;
        if(!aml_name(c,&name))return 0;
        if(op==0x14){
            if(!aml_byte(c,&v)||!aml_skip(c,end))return 0;
            s->methods++; /* Opaque body: never executed or interpreted. */
        }else{
            if(op==0x83)for(unsigned i=0;i<6;i++)if(!aml_byte(c,&v))return 0;
            if(!aml_terms(c,s,depth+1))return 0;
        }
        if(c->p!=end)return 0;
        c->end=outer;
    }
    return 1;
}
static int aml_static_scan(const uint8_t *data,unsigned n,struct aml_summary *out){
    if(!data||!out||!n||n>262144)return 0;
    struct aml_cursor c={data,data+n,n};
    struct aml_summary s={0};
    if(!aml_terms(&c,&s,0)||c.p!=c.end)return 0;
    *out=s;return 1;
}
#endif

