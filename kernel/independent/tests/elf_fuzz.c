/* Host-only fuzz target. No guest memory is mapped or executed. */
#include "../elf.h"
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
static unsigned len16(const uint8_t *p){return p[0]|(unsigned)p[1]<<8;}
static int span(uintptr_t a,uintptr_t base,size_t n){return a>=base&&a-base<n;}
static void verify(const struct elf_image *e,int main_image){
    if(!e->linked||e->reloc_count>ELF_RELOC_MAX||e->module_mask>=1u<<ELF_MODULES)abort();
    for(unsigned i=0;i<e->reloc_count;i++){
        uintptr_t a=e->reloc[i].address,v=e->reloc[i].value;
        int target=main_image&&e->data_mem_size>=8&&span(a,e->bias+e->data_addr,e->data_mem_size-7);
        int value=main_image&&(span(v,e->bias+e->code_addr,e->code_size)||span(v,e->bias+e->data_addr,e->data_mem_size));
        for(unsigned j=0;j<ELF_MODULES;j++)if(e->module_mask&(1u<<j)){
            const struct elf_module *m=&e->modules[j];
            target|=m->mem_size>=8&&span(a,m->bias+0x10000,m->mem_size-7);
            value|=span(v,m->bias+0x1000,m->code_size)||span(v,m->bias+0x10000,m->mem_size);
        }
        if(!target||!value||(a&7))abort();
        for(unsigned j=0;j<i;j++)if(e->reloc[j].address==a)abort();
    }
}
int LLVMFuzzerTestOneInput(const uint8_t *data,size_t size){
    struct elf_image e;
    if(size<4){elf_validate(data,size,&e);return 0;}
    size_t main=len16(data),first=len16(data+2);
    data+=4;size-=4;
    if(main>size||first>size-main){elf_validate(data,size,&e);return 0;}
    struct elf_source src[2]={{data+main,first},{data+main+first,size-main-first}};
    if(elf_validate(data,main,&e)&&e.dynamic&&elf_link(&e,src))verify(&e,1);
    for(unsigned i=0;i<ELF_MODULES;i++)if(elf_library_plan(&e,src,i)){
        verify(&e,0);
        for(unsigned j=0;j<ELF_MODULES;j++)if(e.module_mask&(1u<<j))
            (void)elf_library_symbol(src,&e.modules[j],j,"leaf");
    }
    return 0;
}
