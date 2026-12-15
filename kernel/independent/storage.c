#include "storage.h"
#include "block.h"
#include "scsi.h"
#include "usb.h"
#include "console.h"
struct device {const char *name;uint64_t (*capacity)(void);int (*read)(uint64_t,uint8_t *);};
static const struct device devices[ST_COUNT]={
    {"virtio",block_capacity,block_read},{"usb",scsi_capacity,scsi_read},
    {"nvme",nvme_capacity,nvme_read},{"ahci",ahci_capacity,ahci_read}
};
static unsigned scanned;
static int same(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
int storage_find(const char *s){for(unsigned i=0;i<ST_COUNT;i++)if(same(s,devices[i].name))return (int)i;return -1;}
uint64_t storage_capacity(unsigned id){return id<ST_COUNT?devices[id].capacity():0;}
int storage_read(unsigned id,uint64_t lba,uint8_t *out){
    return id<ST_COUNT&&out&&lba<storage_capacity(id)&&devices[id].read(lba,out);
}
void storage_scan(void){
    if(scanned)return;
    /* Deliberate opt-in, only the KVM hypervisor signature accepted. */
    unsigned a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1),"c"(0));
    if(!(c&(1u<<31))){serial("storage scan requires KVM\r\n");return;}
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(0x40000000),"c"(0));
    if(b!=0x4b4d564b||c!=0x564b4d56||d!=0x4d){serial("storage scan requires KVM\r\n");return;}
    scanned=1;
    (void)nvme_init();(void)ahci_init();
}
void storage_status(void){
    usb_poll();
    for(unsigned i=0;i<ST_COUNT;i++){
        serial(devices[i].name);serial(": ");console_number(storage_capacity(i));
        serial(i==ST_VIRTIO&&block_writable()?" sectors rw\r\n":" sectors ro\r\n");
    }
}
/* IEEE CRC-32, identical on-disk format. Table is immutable. */
static const uint32_t crc_table[256]={
    0x00000000u,0x77073096u,0xee0e612cu,0x990951bau,0x076dc419u,0x706af48fu,0xe963a535u,0x9e6495a3u,
    0x0edb8832u,0x79dcb8a4u,0xe0d5e91eu,0x97d2d988u,0x09b64c2bu,0x7eb17cbdu,0xe7b82d07u,0x90bf1d91u,
    0x1db71064u,0x6ab020f2u,0xf3b97148u,0x84be41deu,0x1adad47du,0x6ddde4ebu,0xf4d4b551u,0x83d385c7u,
    0x136c9856u,0x646ba8c0u,0xfd62f97au,0x8a65c9ecu,0x14015c4fu,0x63066cd9u,0xfa0f3d63u,0x8d080df5u,
    0x3b6e20c8u,0x4c69105eu,0xd56041e4u,0xa2677172u,0x3c03e4d1u,0x4b04d447u,0xd20d85fdu,0xa50ab56bu,
    0x35b5a8fau,0x42b2986cu,0xdbbbc9d6u,0xacbcf940u,0x32d86ce3u,0x45df5c75u,0xdcd60dcfu,0xabd13d59u,
    0x26d930acu,0x51de003au,0xc8d75180u,0xbfd06116u,0x21b4f4b5u,0x56b3c423u,0xcfba9599u,0xb8bda50fu,
    0x2802b89eu,0x5f058808u,0xc60cd9b2u,0xb10be924u,0x2f6f7c87u,0x58684c11u,0xc1611dabu,0xb6662d3du,
    0x76dc4190u,0x01db7106u,0x98d220bcu,0xefd5102au,0x71b18589u,0x06b6b51fu,0x9fbfe4a5u,0xe8b8d433u,
    0x7807c9a2u,0x0f00f934u,0x9609a88eu,0xe10e9818u,0x7f6a0dbbu,0x086d3d2du,0x91646c97u,0xe6635c01u,
    0x6b6b51f4u,0x1c6c6162u,0x856530d8u,0xf262004eu,0x6c0695edu,0x1b01a57bu,0x8208f4c1u,0xf50fc457u,
    0x65b0d9c6u,0x12b7e950u,0x8bbeb8eau,0xfcb9887cu,0x62dd1ddfu,0x15da2d49u,0x8cd37cf3u,0xfbd44c65u,
    0x4db26158u,0x3ab551ceu,0xa3bc0074u,0xd4bb30e2u,0x4adfa541u,0x3dd895d7u,0xa4d1c46du,0xd3d6f4fbu,
    0x4369e96au,0x346ed9fcu,0xad678846u,0xda60b8d0u,0x44042d73u,0x33031de5u,0xaa0a4c5fu,0xdd0d7cc9u,
    0x5005713cu,0x270241aau,0xbe0b1010u,0xc90c2086u,0x5768b525u,0x206f85b3u,0xb966d409u,0xce61e49fu,
    0x5edef90eu,0x29d9c998u,0xb0d09822u,0xc7d7a8b4u,0x59b33d17u,0x2eb40d81u,0xb7bd5c3bu,0xc0ba6cadu,
    0xedb88320u,0x9abfb3b6u,0x03b6e20cu,0x74b1d29au,0xead54739u,0x9dd277afu,0x04db2615u,0x73dc1683u,
    0xe3630b12u,0x94643b84u,0x0d6d6a3eu,0x7a6a5aa8u,0xe40ecf0bu,0x9309ff9du,0x0a00ae27u,0x7d079eb1u,
    0xf00f9344u,0x8708a3d2u,0x1e01f268u,0x6906c2feu,0xf762575du,0x806567cbu,0x196c3671u,0x6e6b06e7u,
    0xfed41b76u,0x89d32be0u,0x10da7a5au,0x67dd4accu,0xf9b9df6fu,0x8ebeeff9u,0x17b7be43u,0x60b08ed5u,
    0xd6d6a3e8u,0xa1d1937eu,0x38d8c2c4u,0x4fdff252u,0xd1bb67f1u,0xa6bc5767u,0x3fb506ddu,0x48b2364bu,
    0xd80d2bdau,0xaf0a1b4cu,0x36034af6u,0x41047a60u,0xdf60efc3u,0xa867df55u,0x316e8eefu,0x4669be79u,
    0xcb61b38cu,0xbc66831au,0x256fd2a0u,0x5268e236u,0xcc0c7795u,0xbb0b4703u,0x220216b9u,0x5505262fu,
    0xc5ba3bbeu,0xb2bd0b28u,0x2bb45a92u,0x5cb36a04u,0xc2d7ffa7u,0xb5d0cf31u,0x2cd99e8bu,0x5bdeae1du,
    0x9b64c2b0u,0xec63f226u,0x756aa39cu,0x026d930au,0x9c0906a9u,0xeb0e363fu,0x72076785u,0x05005713u,
    0x95bf4a82u,0xe2b87a14u,0x7bb12baeu,0x0cb61b38u,0x92d28e9bu,0xe5d5be0du,0x7cdcefb7u,0x0bdbdf21u,
    0x86d3d2d4u,0xf1d4e242u,0x68ddb3f8u,0x1fda836eu,0x81be16cdu,0xf6b9265bu,0x6fb077e1u,0x18b74777u,
    0x88085ae6u,0xff0f6a70u,0x66063bcau,0x11010b5cu,0x8f659effu,0xf862ae69u,0x616bffd3u,0x166ccf45u,
    0xa00ae278u,0xd70dd2eeu,0x4e048354u,0x3903b3c2u,0xa7672661u,0xd06016f7u,0x4969474du,0x3e6e77dbu,
    0xaed16a4au,0xd9d65adcu,0x40df0b66u,0x37d83bf0u,0xa9bcae53u,0xdebb9ec5u,0x47b2cf7fu,0x30b5ffe9u,
    0xbdbdf21cu,0xcabac28au,0x53b39330u,0x24b4a3a6u,0xbad03605u,0xcdd70693u,0x54de5729u,0x23d967bfu,
    0xb3667a2eu,0xc4614ab8u,0x5d681b02u,0x2a6f2b94u,0xb40bbe37u,0xc30c8ea1u,0x5a05df1bu,0x2d02ef8du,
};
uint32_t storage_crc(const uint8_t *p,unsigned n){
    uint32_t c=~0u;
    for(unsigned i=0;i<n;i++)c=(c>>8)^crc_table[(c^p[i])&255u];
    return ~c;
}
static uint8_t sector[512];
static void print_sector(const uint8_t *p){
    serial("sector CRC32: ");console_number(storage_crc(p,512));serial("\r\n");
}
int storage_sector(unsigned id,uint64_t lba){
    usb_poll();
    uint64_t cap=storage_capacity(id);
    if(!cap)return -19;
    if(lba>=cap)return -22;
    if(!storage_read(id,lba,sector))return -5;
    print_sector(sector);return 0;
}
#define MAX_PARTS 128
struct header {uint64_t current,backup,first,last,entries;uint32_t count,size,crc;uint8_t guid[16];};
static uint8_t primary[MAX_PARTS*128],backup[MAX_PARTS*128];
static struct header h;
static uint32_t le32(const uint8_t *p){return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint64_t le64(const uint8_t *p){return le32(p)|((uint64_t)le32(p+4)<<32);}
static int equal(const uint8_t *a,const uint8_t *b,unsigned n){for(unsigned i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int zero(const uint8_t *p,unsigned n){for(unsigned i=0;i<n;i++)if(p[i])return 0;return 1;}
static int parse_header(uint8_t *p,uint64_t cap,uint64_t lba,struct header *out){
    if(!equal(p,(const uint8_t *)"EFI PART",8)||le32(p+8)!=0x10000||le32(p+12)!=92||le32(p+20))return 0;
    uint32_t crc=le32(p+16);for(unsigned i=16;i<20;i++)p[i]=0;
    if(storage_crc(p,92)!=crc)return 0;
    struct header x={.current=le64(p+24),.backup=le64(p+32),.first=le64(p+40),.last=le64(p+48),
                     .entries=le64(p+72),.count=le32(p+80),.size=le32(p+84),.crc=le32(p+88)};
    for(unsigned i=0;i<16;i++)x.guid[i]=p[56+i];
    if(cap<6||x.current!=lba||x.backup!=(lba==1?cap-1:1)||(lba!=1&&lba!=cap-1)||
       x.first<3||x.first>x.last||x.last>=cap-1||zero(x.guid,16)||!x.count||x.count>MAX_PARTS||x.size!=128)return 0;
    uint64_t n=(x.count*128+511)/512;
    if(lba==1){if(x.entries<2||x.entries>=x.first||n>x.first-x.entries)return 0;}
    else if(x.entries<=x.last||x.entries>=lba||n>lba-x.entries)return 0;
    *out=x;return 1;
}
static int load(unsigned id,const struct header *x,uint8_t *buf){
    unsigned n=(x->count*128+511)/512;
    for(unsigned i=0;i<n;i++)if(!storage_read(id,x->entries+i,buf+i*512))return 0;
    return storage_crc(buf,x->count*128)==x->crc;
}
static int validate_parts(const struct header *x,const uint8_t *buf){
    for(unsigned i=0;i<x->count;i++){
        const uint8_t *a=buf+i*128;
        if(zero(a,16))continue;
        uint64_t first=le64(a+32),last=le64(a+40);
        if(zero(a+16,16)||first<x->first||last>x->last||first>last)return 0;
        for(unsigned j=0;j<i;j++){
            const uint8_t *b=buf+j*128;if(zero(b,16))continue;
            if(equal(a+16,b+16,16)||(first<=le64(b+40)&&le64(b+32)<=last))return 0;
        }
    }return 1;
}
static int inspect(unsigned id){
    usb_poll();uint64_t cap=storage_capacity(id);
    if(!cap)return -19;
    if(cap<6||!storage_read(id,0,sector))return -5;
    if(sector[510]!=0x55||sector[511]!=0xaa)return -22;
    unsigned protective=0;
    for(unsigned i=0;i<4;i++){
        const uint8_t *p=sector+446+16*i;
        if(!p[4])continue;
        if(p[4]!=0xee||p[0]||le32(p+8)!=1||le32(p+12)!=(cap-1>UINT32_MAX?UINT32_MAX:(uint32_t)(cap-1)))return -22;
        protective++;
    }
    if(protective!=1)return -22;
    struct header other;
    if(!storage_read(id,1,sector)||!parse_header(sector,cap,1,&h)||!load(id,&h,primary)||
       !storage_read(id,cap-1,sector)||!parse_header(sector,cap,cap-1,&other)||!load(id,&other,backup))return -22;
    if(h.first!=other.first||h.last!=other.last||h.count!=other.count||h.crc!=other.crc||
       !equal(h.guid,other.guid,16)||!equal(primary,backup,h.count*128)||!validate_parts(&h,primary))return -22;
    return 0;
}
/* Private GhostFS partition type: 4e5d5a7b-71c0-4d5b-9f27-684f53524653.
 * Require matching, validated primary/backup GPT and exactly one
 * candidate. Never select a generic Linux/data/EFI partition. */
int storage_ghost_partition(unsigned id,const uint8_t *root_id,uint64_t *first,uint64_t *count){
    static const uint8_t type[16]={0x7b,0x5a,0x5d,0x4e,0xc0,0x71,0x5b,0x4d,0x9f,0x27,0x68,0x4f,0x53,0x52,0x46,0x53};
    if(!root_id||zero(root_id,16)||!first||!count||inspect(id))return 0;
    unsigned matches=0,identity=0;uint64_t start=0,n=0;
    for(unsigned i=0;i<h.count;i++){
        const uint8_t *p=primary+i*128;
        if(equal(p,type,16)){matches++;identity=equal(p+16,root_id,16);start=le64(p+32);n=le64(p+40)-start+1;}
    }
    if(matches!=1||!identity)return 0;
    *first=start;*count=n;return 1;
}
int gpt_list(unsigned id){
    int r=inspect(id);if(r<0)return r;
    serial("GPT valid (primary and backup)\r\n");
    for(unsigned i=0;i<h.count;i++){
        const uint8_t *p=primary+i*128;
        if(zero(p,16))continue;
        serial("partition ");console_number(i+1);serial(" start ");console_number(le64(p+32));
        serial(" end ");console_number(le64(p+40));serial("\r\n");
    }return 0;
}
int gpt_sector(unsigned id,unsigned part,uint64_t offset){
    int r=inspect(id);if(r<0)return r;
    if(!part||part>h.count)return -22;
    const uint8_t *p=primary+(part-1)*128;
    if(zero(p,16)||offset>le64(p+40)-le64(p+32))return -22;
    return storage_sector(id,le64(p+32)+offset);
}
int storage_test(void){
    if(storage_crc((const uint8_t *)"123456789",9)!=0xcbf43926u||storage_find("nvme")!=ST_NVME||storage_find("bad")!=-1)return 0;
    struct header x={.first=34,.last=99,.count=2};
    uint8_t b[256]={0};b[0]=1;b[16]=1;b[32]=34;b[40]=50;
    if(!validate_parts(&x,b))return 0;
    b[128]=1;b[144]=2;b[160]=50;b[168]=60;
    if(validate_parts(&x,b))return 0;
    b[160]=51;if(!validate_parts(&x,b))return 0;
    b[144]=1;if(validate_parts(&x,b))return 0;
    return !storage_read(ST_COUNT,0,b);
}
