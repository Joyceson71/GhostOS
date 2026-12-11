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
int elf_validate(const uint8_t *bytes,size_t size,struct elf_image *out) {
    if(!bytes||!out||size<sizeof(struct ehdr)||size>65536)return 0;
    struct ehdr h;
    copy(&h,bytes,sizeof h);
    if(h.ident[0]!=0x7f||h.ident[1]!='E'||h.ident[2]!='L'||h.ident[3]!='F'||
       h.ident[4]!=2||h.ident[5]!=1||h.ident[6]!=1||h.ident[7]!=0||
       h.type!=2||h.machine!=62||h.version!=1||h.flags||h.ehsize!=sizeof h||
       h.phentsize!=sizeof(struct phdr)||h.phnum!=2||h.phoff<sizeof h||
       h.phoff>size||2*sizeof(struct phdr)>size-h.phoff)return 0;
    struct elf_image result={0};
    uint64_t offsets[2],ends[2];
    for(unsigned i=0;i<2;i++){
        struct phdr p;copy(&p,bytes+h.phoff+i*sizeof p,sizeof p);
        if(p.type!=1||p.align!=USER_PAGE||p.offset%USER_PAGE||
           p.offset<h.phoff+2*sizeof p||p.offset>size||
           !p.memsz||p.memsz>USER_PAGE||p.filesz>p.memsz||p.filesz>size-p.offset||
           p.paddr!=p.vaddr)return 0;
        offsets[i]=p.offset;ends[i]=p.offset+p.filesz;
        if(p.vaddr==USER_CODE&&p.flags==5&&!result.code&&p.filesz){
            if(h.entry<p.vaddr||h.entry-p.vaddr>=p.filesz)return 0;
            result.code=bytes+p.offset;result.code_size=p.filesz;result.entry=h.entry;
        }else if(p.vaddr==USER_DATA&&p.flags==6&&!result.data){
            result.data=bytes+p.offset;result.data_size=p.filesz;result.data_mem_size=p.memsz;
        }else return 0;
    }
    if(!result.code||!result.data||(offsets[0]<ends[1]&&offsets[1]<ends[0]))return 0;
    *out=result;return 1;
}
