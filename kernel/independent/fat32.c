#include "fat32.h"
#include "storage.h"
#define MAX_CHAIN 128u
#define MAX_ENTRIES 4096u
static struct {uint64_t base,total,fat,data;uint32_t clusters,root,spc,fatsz;unsigned mounted;} fs;
static uint8_t sector[512],fatbuf[512];
static uint16_t le16(const uint8_t *p){return p[0]|((uint16_t)p[1]<<8);}
static uint32_t le32(const uint8_t *p){return le16(p)|((uint32_t)le16(p+2)<<16);}
static int valid(uint32_t c){return c>=2&&c<=fs.clusters+1;}
void fat_unmount(void){fs.mounted=0;}
int fat_mounted(void){if(!storage_capacity(ST_USB))fat_unmount();return fs.mounted!=0;}
static int read_sector(uint64_t lba,uint8_t *b){
    if(!storage_read(ST_USB,lba,b)){fat_unmount();return 0;}return 1;
}
static int bpb(uint64_t base,uint64_t limit){
    if(sector[510]!=0x55||sector[511]!=0xaa||le16(sector+11)!=512||
       (sector[0]!=0xeb&&sector[0]!=0xe9))return 0;
    unsigned spc=sector[13],reserved=le16(sector+14),nf=sector[16];
    uint32_t total=le32(sector+32),size=le32(sector+36),root=le32(sector+44);
    unsigned flags=le16(sector+40),active=(flags&128)?flags&15:0;
    if(!spc||spc>128||(spc&(spc-1))||!reserved||!nf||nf>2||active>=nf||
       le16(sector+17)||le16(sector+19)||le16(sector+22)||le16(sector+42)||
       !size||!total||total>limit)return 0;
    uint64_t meta=(uint64_t)reserved+(uint64_t)nf*size;
    if(meta>=total)return 0;
    uint32_t clusters=(uint32_t)((total-meta)/spc);
    if(clusters<65525||clusters>0x0fffffee||root<2||root>clusters+1||
       (uint64_t)size*128<clusters+2)return 0;
    fs.base=base;fs.total=total;fs.fat=base+reserved+(uint64_t)active*size;
    fs.data=base+meta;fs.clusters=clusters;fs.root=root;fs.spc=spc;fs.fatsz=size;
    fs.mounted=1;return 1;
}
int fat_mount(void){
    fat_unmount();uint64_t cap=storage_capacity(ST_USB);
    if(!cap)return -19;
    if(!read_sector(0,sector))return -5;
    if(bpb(0,cap))return 0;
    if(sector[510]!=0x55||sector[511]!=0xaa)return -22;
    /* Only one FAT32 primary partition; reject ambiguous candidates. */
    uint64_t start=0,count=0;
    for(unsigned i=0;i<4;i++){
        const uint8_t *p=sector+446+16*i;
        if(p[4]!=0x0b&&p[4]!=0x0c)continue;
        uint64_t a=le32(p+8),n=le32(p+12);
        if(start||!a||!n||a>=cap||n>cap-a)return -22;
        start=a;count=n;
    }
    if(!start)return -22;
    if(!read_sector(start,sector))return -5;
    return bpb(start,count)?0:-22;
}
static int next(uint32_t c,uint32_t *out){
    if(!valid(c)||!read_sector(fs.fat+c/128,fatbuf))return -5;
    uint32_t v=le32(fatbuf+4*(c%128))&0x0fffffff;
    if(v>=0x0ffffff8)return 0;
    if(!valid(v))return -5;
    *out=v;return 1;
}
static uint64_t location(uint32_t c){return fs.data+(uint64_t)(c-2)*fs.spc;}
static int seen(uint32_t *chain,unsigned count,uint32_t c){
    for(unsigned i=0;i<count;i++)if(chain[i]==c)return 1;
    return 0;
}
struct entry {uint32_t cluster,size;unsigned dir;char name[13];};
static int good(unsigned c){
    return (c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-';
}
static int decode(const uint8_t *p,struct entry *e){
    if(p[0]==0xe5||p[0]=='.'||(p[11]&0xc8)||p[11]==0x0f)return 0;
    unsigned n=0;
    for(unsigned i=0;i<8&&p[i]!=' ';i++){if(!good(p[i]))return 0;e->name[n++]=(char)p[i];}
    if(!n)return 0;
    if(p[8]!=' '){e->name[n++]='.';for(unsigned i=8;i<11&&p[i]!=' ';i++){if(!good(p[i]))return 0;e->name[n++]=(char)p[i];}}
    e->name[n]=0;e->dir=!!(p[11]&16);
    e->cluster=(((uint32_t)le16(p+20)<<16)|le16(p+26))&0x0fffffff;
    e->size=le32(p+28);return 1;
}
static int match(const char *a,const char *b){
    while(*a&&*a==*b){a++;b++;}return *a==*b;
}
/* Scan directory in disk order, bounded by clusters and total records. */
static int scan(uint32_t c,const char *name,unsigned target,struct entry *e){
    uint32_t chain[MAX_CHAIN];unsigned count=0,index=0,records=0;
    while(valid(c)&&count<MAX_CHAIN&&!seen(chain,count,c)){
        chain[count++]=c;
        for(unsigned s=0;s<fs.spc;s++){
            if(!read_sector(location(c)+s,sector))return -5;
            for(unsigned off=0;off<512;off+=32){
                if(++records>MAX_ENTRIES)return -75;
                if(!sector[off])return 0;
                if(decode(sector+off,e)){
                    if(name?match(name,e->name):index++==target)return 1;
                }
            }
        }
        uint32_t nc;int r=next(c,&nc);if(r<=0)return r;c=nc;
    }
    return -5;
}
static int lookup(const char *path,struct entry *out){
    if(!fat_mounted())return -19;
    if(*path++!='/')return -22;
    *out=(struct entry){.cluster=fs.root,.dir=1};
    unsigned depth=0;
    while(*path){
        if(++depth>8||!out->dir)return -20;
        char name[13];unsigned n=0;
        while(*path&&*path!='/'){
            unsigned c=(uint8_t)*path++;
            if(c>='a'&&c<='z')c-=32;
            if(n==12||(!good(c)&&c!='.'))return -22;
            name[n++]=(char)c;
        }
        if(!n)return -22;
        name[n]=0;
        if(match(name,".")||match(name,".."))return -22;
        if(!valid(out->cluster))return -5;
        int r=scan(out->cluster,name,0,out);
        if(r<=0)return r?r:-2;
        if(*path++==0)return 0;
        if(!*path)return -22;
    }
    return 0;
}
int fat_list(const char *path,unsigned *cursor,struct vfs_dirent *entry){
    struct entry dir,e;int r=lookup(path,&dir);
    if(r<0)return r;
    if(!dir.dir)return -20;
    if(*cursor>=MAX_ENTRIES)return -75;
    r=scan(dir.cluster,0,*cursor,&e);
    if(r==1){
        *entry=(struct vfs_dirent){.type=e.dir?VFS_DIR:VFS_FILE};
        for(unsigned i=0;e.name[i];i++)entry->name[i]=e.name[i];
        (*cursor)++;
    }
    return r;
}
int fat_read(const char *path,uint8_t *out,unsigned cap){
    struct entry e;int r=lookup(path,&e);if(r<0)return r;
    if(e.dir)return -21;
    if(e.size>cap||e.size>16384)return -27;
    if(!e.size)return e.cluster==0?0:-5;
    uint32_t c=e.cluster,chain[MAX_CHAIN];unsigned count=0,done=0;
    while(done<e.size&&valid(c)&&count<MAX_CHAIN&&!seen(chain,count,c)){
        chain[count++]=c;
        for(unsigned s=0;s<fs.spc&&done<e.size;s++){
            if(!read_sector(location(c)+s,sector))return -5;
            unsigned n=e.size-done;if(n>512)n=512;
            for(unsigned i=0;i<n;i++)out[done+i]=sector[i];
            done+=n;
        }
        uint32_t nc;int step=next(c,&nc);
        if(done==e.size)return step==0?(int)done:-5;
        if(step!=1)return -5;
        c=nc;
    }
    return -5;
}
