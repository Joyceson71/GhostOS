#include "elf.h"
#include "user.h"
#include "process.h"
struct ehdr {
    uint8_t ident[16];
    uint16_t type,machine;
    uint32_t version;
    uint64_t entry,phoff,shoff;
    uint32_t flags;
    uint16_t ehsize,phentsize,phnum,shentsize,shnum,shstrndx;
};
struct phdr {uint32_t type,flags;uint64_t offset,vaddr,paddr,filesz,memsz,align;};
_Static_assert(sizeof(struct ehdr)==64,"ELF header");
_Static_assert(sizeof(struct phdr)==56,"ELF program header");
static void copy(void *to,const void *from,size_t len) {
    for(size_t i=0;i<len;i++)((uint8_t *)to)[i]=((const uint8_t *)from)[i];
}

static int parse(const uint8_t *bytes,size_t size,struct elf_image *out,int library){
    if(!bytes||!out||size<sizeof(struct ehdr)||size>65536)return 0;
    struct ehdr h;copy(&h,bytes,sizeof h);
    if(h.ident[0]!=0x7f||h.ident[1]!='E'||h.ident[2]!='L'||h.ident[3]!='F'||
       h.ident[4]!=2||h.ident[5]!=1||h.ident[6]!=1||h.ident[7]!=0||
       (library?h.type!=3:(h.type!=2&&h.type!=3))||h.machine!=62||h.version!=1||h.flags||h.ehsize!=sizeof h||
       h.phentsize!=sizeof(struct phdr)||h.phnum<2||h.phnum>3||h.phoff<sizeof h||
       h.phoff>size||h.phnum*sizeof(struct phdr)>size-h.phoff)return 0;
    struct elf_image e={0};e.pie=!library&&h.type==3;
    struct phdr dyn={0};
    uint64_t offsets[2],ends[2];unsigned loads=0;
    for(unsigned i=0;i<h.phnum;i++){
        struct phdr p;copy(&p,bytes+h.phoff+i*sizeof p,sizeof p);
        if(p.offset>size||p.filesz>size-p.offset||p.filesz>p.memsz||p.paddr!=p.vaddr)return 0;
        if(p.type==2){
            if(dyn.type||p.flags!=6||!p.filesz||p.filesz!=p.memsz||p.filesz>1024||p.filesz%16||p.align!=8)return 0;
            dyn=p;continue;
        }
        if(p.type!=1||loads==2||p.align!=USER_PAGE||p.offset%USER_PAGE||
           p.offset<h.phoff+h.phnum*sizeof p||!p.memsz||p.memsz>ELF_SEG_MAX)return 0;
        offsets[loads]=p.offset;ends[loads++]=p.offset+p.filesz;
        if(p.flags==5&&!e.code&&p.filesz){
            if(p.memsz!=p.filesz)return 0;
            if((library||e.pie)?p.vaddr!=0x1000:(p.vaddr!=USER_CODE&&p.vaddr!=ELF_RX_BASE))return 0;
            if(!library&&(h.entry<p.vaddr||h.entry-p.vaddr>=p.filesz))return 0;
            e.code=bytes+p.offset;e.code_size=p.filesz;e.code_addr=p.vaddr;e.entry=h.entry;
        }else if(p.flags==6&&!e.data){
            e.data=bytes+p.offset;e.data_size=p.filesz;e.data_mem_size=p.memsz;e.data_addr=p.vaddr;
        }else return 0;
    }
    if(loads!=2||!e.code||!e.data||(offsets[0]<ends[1]&&offsets[1]<ends[0]))return 0;
    e.extended=library||e.pie||e.code_addr==ELF_RX_BASE;
    if(e.data_addr!=((library||e.pie)?0x10000:e.extended?ELF_RW_BASE:USER_DATA))return 0;
    if(!e.extended&&(e.code_size>USER_PAGE||e.data_mem_size>USER_PAGE||dyn.type))return 0;
    if(library&&(!dyn.type||h.entry))return 0;
    if(e.pie&&!dyn.type)return 0;
    if(dyn.type){
        if(dyn.vaddr<e.data_addr||dyn.vaddr-e.data_addr>e.data_size||
           dyn.filesz>e.data_size-(dyn.vaddr-e.data_addr)||
           bytes+dyn.offset!=e.data+(dyn.vaddr-e.data_addr))return 0;
        e.dynamic=1;e.dyn_addr=dyn.vaddr;e.dyn_size=dyn.filesz;
    }
    *out=e;return 1;
}
int elf_validate(const uint8_t *bytes,size_t size,struct elf_image *out){return parse(bytes,size,out,0);}
struct dynamic {int64_t tag;uint64_t value;};
struct symbol {uint32_t name;uint8_t info,other;uint16_t section;uint64_t value,size;};
struct rela {uint64_t offset,info;int64_t addend;};
struct dyninfo {uint64_t hash,str,sym,strsz,syment,rela,relasz,relaent,jmp,pltsz,pltrel,needed[ELF_MODULES],soname;unsigned need,name,deps;};
static const uint8_t *rx(const struct elf_image *e,uint64_t a,uint64_t n){
    if(a<e->code_addr||a-e->code_addr>e->code_size||n>e->code_size-(a-e->code_addr))return 0;
    return e->code+(a-e->code_addr);
}
static int inside(const struct elf_image *e,uint64_t a,uint64_t n){
    return (a>=e->code_addr&&a-e->code_addr<e->code_size&&n<=e->code_size-(a-e->code_addr))||
           (a>=e->data_addr&&a-e->data_addr<e->data_mem_size&&n<=e->data_mem_size-(a-e->data_addr));
}
static int eq(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static const char *name_at(const struct elf_image *e,const struct dyninfo *d,uint64_t off){
    if(off>=d->strsz)return 0;
    const uint8_t *p=rx(e,d->str,d->strsz);if(!p)return 0;
    for(uint64_t i=off;i<d->strsz;i++)if(!p[i])return (const char *)p+off;
    return 0;
}
static int info(const struct elf_image *e,struct dyninfo *d,unsigned *count,int library){
    *d=(struct dyninfo){0};uint64_t seen=0;unsigned ended=0,flags1=0,relacount=0;
    for(unsigned i=0;i<e->dyn_size/16;i++){
        struct dynamic v;copy(&v,e->data+(e->dyn_addr-e->data_addr)+i*16,16);
        if(!v.tag){if(v.value)return 0;ended=1;continue;}
        if(ended)return 0;
        if(v.tag>1&&v.tag<64){uint64_t bit=1ULL<<v.tag;if(seen&bit)return 0;seen|=bit;}
        switch(v.tag){
            case 1:if(d->need==ELF_MODULES)return 0;d->needed[d->need++]=v.value;break;
            case 2:d->pltsz=v.value;break;
            case 3:if(v.value<e->data_addr||v.value-e->data_addr>=e->data_mem_size)return 0;break;
            case 4:d->hash=v.value;break;
            case 5:d->str=v.value;break;
            case 6:d->sym=v.value;break;
            case 7:d->rela=v.value;break;
            case 8:d->relasz=v.value;break;
            case 9:d->relaent=v.value;break;
            case 10:d->strsz=v.value;break;
            case 11:d->syment=v.value;break;
            case 14:d->name=1;d->soname=v.value;break;
            case 20:d->pltrel=v.value;break;
            case 21:if(v.value)return 0;break;
            case 23:d->jmp=v.value;break;
            case 30:if(v.value&~8ULL)return 0;break;
            case 0x6ffffffb:if(flags1++||(v.value&~0x08000001ULL))return 0;break;
            case 0x6ffffff9:if(relacount++||v.value>ELF_RELOC_MAX)return 0;break;
            default:return 0;
        }
    }
    if(!ended||!d->hash||!d->str||!d->sym||!d->strsz||d->strsz>4096||d->syment!=24||
       (d->relasz&&(d->relaent!=24||d->relasz%24||!rx(e,d->rela,d->relasz)))||
       (d->pltsz&&(d->pltrel!=7||d->pltsz%24||!rx(e,d->jmp,d->pltsz)))||
       d->relasz/24+d->pltsz/24>ELF_RELOC_MAX)return 0;
    if(d->relasz&&d->pltsz&&d->rela<d->jmp+d->pltsz&&d->jmp<d->rela+d->relasz)return 0;
    const uint8_t *h=rx(e,d->hash,8);if(!h)return 0;
    uint32_t buckets,n;copy(&buckets,h,4);copy(&n,h+4,4);
    if(!buckets||buckets>128||!n||n>128||!rx(e,d->hash,8+4ULL*(buckets+n))||!rx(e,d->sym,24ULL*n)||!rx(e,d->str,d->strsz))return 0;
    if(library?!d->name:d->name)return 0;
    for(unsigned i=0;i<d->need;i++){
        int id=elf_library_id(name_at(e,d,d->needed[i]));
        if(id<0||(d->deps&(1u<<id)))return 0;
        d->deps|=1u<<id;
    }
    if(!library&&!e->pie&&!d->deps)return 0;
    for(unsigned i=0;i<n;i++){struct symbol sym;copy(&sym,rx(e,d->sym+24ULL*i,24),24);if(!name_at(e,d,sym.name))return 0;}
    *count=n;return 1;
}
static int symbol_value(const struct elf_image *e,const struct symbol *s,uint64_t bias,uint64_t *v){
    unsigned type=s->info&15;
    if(!s->section||s->section>=0xff00||s->other|| (type!=0&&type!=1&&type!=2)||
       !inside(e,s->value,s->size?s->size:1))return 0;
    if(type==2&&(s->value<e->code_addr||s->value-e->code_addr>=e->code_size))return 0;
    if(type==1&&(s->value<e->data_addr||s->value-e->data_addr>=e->data_mem_size))return 0;
    *v=bias+s->value;return 1;
}

int elf_library_id(const char *name){
    if(!name)return -1;
    return eq(name,"libghost.so")?0:eq(name,"libextra.so")?1:-1;
}
struct link_graph {
    struct elf_image image[ELF_MODULES];
    struct dyninfo dyn[ELF_MODULES];
    unsigned count[ELF_MODULES],visiting,loaded,closure[ELF_MODULES],randomized;
    uintptr_t bias[ELF_MODULES];
};
static int entropy(uint32_t *v){
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(!(c&(1u<<30)))return 0;
    for(unsigned i=0;i<10;i++){
        unsigned char ok;__asm__ volatile("rdrand %0; setc %1":"=r"(*v),"=qm"(ok)::"cc");
        if(ok)return 1;
    }
    return 0;
}
static void biases(struct link_graph *g){
    uint32_t a,b;unsigned first=0,second=1;
    if(entropy(&a)&&entropy(&b)){
        first=a%11;second=b%10;if(second>=first)second++;
        g->randomized=1;
    }
    g->bias[0]=ELF_LIB_BIAS+first*0x20000ULL;
    g->bias[1]=ELF_LIB_BIAS+second*0x20000ULL;
}
static int visit(struct link_graph *g,const struct elf_source *src,unsigned id){
    unsigned bit=1u<<id;
    if(g->visiting&bit)return 0;
    if(g->loaded&bit)return 1;
    g->visiting|=bit;
    struct elf_image *e=&g->image[id];struct dyninfo *d=&g->dyn[id];
    if(!parse(src[id].bytes,src[id].size,e,1)||!info(e,d,&g->count[id],1)||
       elf_library_id(name_at(e,d,d->soname))!=(int)id)return 0;
    g->closure[id]=d->deps;
    for(unsigned j=0;j<ELF_MODULES;j++)if(d->deps&(1u<<j)){
        if(!visit(g,src,j))return 0;
        g->closure[id]|=g->closure[j];
    }
    g->visiting&=~bit;g->loaded|=bit;return 1;
}
static int find_export(const struct elf_image *e,const struct dyninfo *d,unsigned n,uintptr_t bias,
                       const char *name,unsigned type,uint64_t *v){
    unsigned matches=0;uint64_t value=0;
    for(unsigned i=1;i<n;i++){
        struct symbol s;copy(&s,rx(e,d->sym+24ULL*i,24),24);
        if((s.info>>4)==1&&s.section&&eq(name,name_at(e,d,s.name))){
            if((type&&type!=(s.info&15))||!symbol_value(e,&s,bias,&value)||++matches!=1)return 0;
        }
    }
    if(!matches)return 0;
    *v=value;return 1;
}
static int resolve(const struct elf_image *e,const struct dyninfo *d,unsigned n,uint64_t bias,unsigned idx,
                   const struct link_graph *g,unsigned deps,uint64_t *v){
    if(!idx||idx>=n)return 0;
    struct symbol s;copy(&s,rx(e,d->sym+24ULL*idx,24),24);
    if(s.section)return symbol_value(e,&s,bias,v);
    if(s.other||(s.info>>4)!=1)return 0;
    const char *name=name_at(e,d,s.name);unsigned matches=0;uint64_t value;
    if(!name||!*name)return 0;
    for(unsigned i=0;i<ELF_MODULES;i++)if(deps&(1u<<i)){
        if(find_export(&g->image[i],&g->dyn[i],g->count[i],g->bias[i],name,s.info&15,&value)){
            if(++matches!=1)return 0;
            *v=value;
        }
    }
    return matches==1;
}
static int target_value(const struct elf_image *e,uint64_t bias,const struct link_graph *g,unsigned deps,uint64_t val){
    if(val>=bias&&inside(e,val-bias,1))return 1;
    for(unsigned i=0;i<ELF_MODULES;i++)if((deps&(1u<<i))&&val>=g->bias[i]&&inside(&g->image[i],val-g->bias[i],1))return 1;
    return 0;
}
static int relocations(struct elf_image *out,const struct elf_image *e,const struct dyninfo *d,unsigned n,uint64_t bias,
                       const struct link_graph *g,unsigned deps){
    for(unsigned tab=0;tab<2;tab++){
        uint64_t addr=tab?d->jmp:d->rela,size=tab?d->pltsz:d->relasz;
        for(unsigned i=0;i<size/24;i++){
            struct rela r;copy(&r,rx(e,addr+i*24ULL,24),24);
            unsigned kind=(unsigned)r.info,idx=(unsigned)(r.info>>32);
            if(out->reloc_count==ELF_RELOC_MAX||r.offset<e->data_addr||e->data_mem_size<8||
               r.offset-e->data_addr>e->data_mem_size-8||(r.offset&7))return 0;
            /* Do not permit relocations to rewrite PT_DYNAMIC metadata. */
            if(r.offset<e->dyn_addr+e->dyn_size&&r.offset+8>e->dyn_addr)return 0;
            uint64_t val;
            if(kind==8){if(idx||r.addend<0||!inside(e,(uint64_t)r.addend,1))return 0;val=bias+(uint64_t)r.addend;}
            else if(kind==1||kind==6||kind==7){
                if(!resolve(e,d,n,bias,idx,g,deps,&val))return 0;
                if(r.addend<0||r.addend>32768||(kind!=1&&r.addend))return 0;
                val+=(uint64_t)r.addend;
                if(!target_value(e,bias,g,deps,val))return 0;
            }else return 0;
            uintptr_t target=bias+r.offset;
            for(unsigned j=0;j<out->reloc_count;j++)if(out->reloc[j].address==target)return 0;
            out->reloc[out->reloc_count++]=(struct elf_reloc){target,val};
        }
    }
    return 1;
}
static int graph_plan(struct elf_image *out,const struct elf_source *src,unsigned roots,const struct dyninfo *md,unsigned mn){
    struct link_graph g={0};biases(&g);
    out->linked=out->module_mask=out->reloc_count=0;
    for(unsigned i=0;i<ELF_MODULES;i++)if((roots&(1u<<i))&&!visit(&g,src,i))return 0;
    for(unsigned i=0;i<ELF_MODULES;i++)if(g.loaded&(1u<<i)){
        struct elf_image *e=&g.image[i];
        if(!relocations(out,e,&g.dyn[i],g.count[i],g.bias[i],&g,g.closure[i]))return 0;
        out->modules[i]=(struct elf_module){e->code,e->data,e->code_size,e->data_size,e->data_mem_size,g.bias[i]};
    }
    if(md&&!relocations(out,out,md,mn,out->bias,&g,g.loaded))return 0;
    out->module_mask=g.loaded;out->randomized=g.randomized&&g.loaded;out->linked=1;return 1;
}
int elf_link(struct elf_image *e,const struct elf_source *src){
    struct dyninfo md;unsigned mn;
    if(!e->dynamic||!e->extended||!info(e,&md,&mn,0))return 0;
    uint32_t r;
    e->bias=e->pie?0x40200000ULL+(entropy(&r)?r%8:0)*0x20000ULL:0;
    return graph_plan(e,src,md.deps,&md,mn);
}
int elf_library_plan(struct elf_image *e,const struct elf_source *src,unsigned id){
    if(id>=ELF_MODULES)return 0;
    *e=(struct elf_image){0};return graph_plan(e,src,1u<<id,0,0);
}
uint64_t elf_library_symbol(const struct elf_source *src,const struct elf_module *m,unsigned id,const char *name){
    struct elf_image e;struct dyninfo d;unsigned n;uint64_t v;
    if(id>=ELF_MODULES||!m->bias||!parse(src[id].bytes,src[id].size,&e,1)||
       !info(&e,&d,&n,1)||!find_export(&e,&d,n,m->bias,name,0,&v))return 0;
    return v;
}
