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
uint32_t storage_crc(const uint8_t *p,unsigned n){
    uint32_t c=~0u;
    for(unsigned i=0;i<n;i++){c^=p[i];for(unsigned j=0;j<8;j++)c=(c>>1)^((c&1)?0xedb88320u:0);}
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
