#include "ramfs.h"
struct node {
    unsigned type,parent,refs,size;
    char name[32];
    uint8_t data[RAMFS_FILE_MAX];
};
static struct node nodes[RAMFS_NODES+1];
#define LOOKUP_CACHE 16u
static struct {unsigned parent,node;} lookup_cache[LOOKUP_CACHE];
static unsigned lookup_slot(unsigned parent,const char *name){
    unsigned hash=parent;
    for(unsigned i=0;i<=VFS_NAME_MAX&&name[i];i++)hash=hash*33u+(uint8_t)name[i];
    return hash&(LOOKUP_CACHE-1);
}
static int valid(unsigned n){return n&&n<=RAMFS_NODES&&nodes[n].type;}
static int equal(const char *a,const char *b){
    while(*a&&*a==*b){a++;b++;}
    return *a==*b;
}
int ramfs_init(void){
    if(nodes[1].type)return 0;
    nodes[1].type=VFS_DIR;
    return 1;
}
int ramfs_type(unsigned n){return valid(n)?(int)nodes[n].type:-2;}
int ramfs_lookup(unsigned parent,const char *name){
    if(ramfs_type(parent)!=VFS_DIR)return -20;
    unsigned slot=lookup_slot(parent,name);
    unsigned hit=lookup_cache[slot].node;
    /* Revalidate identity on every hit: removal/reuse cannot expose stale names. */
    if(lookup_cache[slot].parent==parent&&valid(hit)&&nodes[hit].parent==parent&&equal(nodes[hit].name,name))return (int)hit;
    for(unsigned i=2;i<=RAMFS_NODES;i++)
        if(nodes[i].type&&nodes[i].parent==parent&&equal(nodes[i].name,name)){
            lookup_cache[slot].parent=parent;lookup_cache[slot].node=i;return (int)i;
        }
    return -2;
}
int ramfs_create(unsigned parent,const char *name,unsigned type){
    int found=ramfs_lookup(parent,name);
    if(found>0)return -17;
    if(found!=-2)return found;
    unsigned n=0;
    while(name[n]&&n<=VFS_NAME_MAX)n++;
    if(!n||n>VFS_NAME_MAX||(type!=VFS_FILE&&type!=VFS_DIR))return -22;
    for(unsigned i=2;i<=RAMFS_NODES;i++)if(!nodes[i].type){
        nodes[i]=(struct node){0};nodes[i].type=type;nodes[i].parent=parent;
        for(unsigned j=0;j<n;j++)nodes[i].name[j]=name[j];
        return (int)i;
    }
    return -28;
}
int ramfs_ref(unsigned n,int delta){
    if(!valid(n))return 0;
    if(delta==1){if(nodes[n].refs==UINT32_MAX)return 0;nodes[n].refs++;}
    else if(delta==-1){if(!nodes[n].refs)return 0;nodes[n].refs--;}
    else return 0;
    return 1;
}
int ramfs_read(unsigned n,unsigned off,uint8_t *buf,unsigned len){
    if(ramfs_type(n)!=VFS_FILE)return -21;
    struct node *p=&nodes[n];
    if(off>=p->size)return 0;
    if(len>p->size-off)len=p->size-off;
    for(unsigned i=0;i<len;i++)buf[i]=p->data[off+i];
    return (int)len;
}
int ramfs_write(unsigned n,unsigned off,const uint8_t *buf,unsigned len){
    if(ramfs_type(n)!=VFS_FILE)return -21;
    struct node *p=&nodes[n];
    if(off>RAMFS_FILE_MAX||len>RAMFS_FILE_MAX-off)return -27;
    if(!len)return 0;
    for(unsigned i=p->size;i<off;i++)p->data[i]=0;
    for(unsigned i=0;i<len;i++)p->data[off+i]=buf[i];
    if(off+len>p->size)p->size=off+len;
    return (int)len;
}
/* Whole-file replacement; old trailing data is scrubbed. */
int ramfs_replace(unsigned n,const uint8_t *buf,unsigned len){
    if(ramfs_type(n)!=VFS_FILE)return -21;
    if(len>RAMFS_FILE_MAX)return -27;
    struct node *p=&nodes[n];
    for(unsigned i=0;i<len;i++)p->data[i]=buf[i];
    for(unsigned i=len;i<p->size;i++)p->data[i]=0;
    p->size=len;return (int)len;
}
int ramfs_list(unsigned n,unsigned cursor,struct vfs_dirent *out,unsigned *next){
    if(ramfs_type(n)!=VFS_DIR)return -20;
    if(cursor>RAMFS_NODES+1)return -22;
    for(unsigned i=cursor<2?2:cursor;i<=RAMFS_NODES;i++)
        if(nodes[i].type&&nodes[i].parent==n){
            *out=(struct vfs_dirent){0};out->type=(uint8_t)nodes[i].type;
            for(unsigned j=0;j<sizeof out->name;j++)out->name[j]=nodes[i].name[j];
            *next=i+1;return 1;
        }
    return 0;
}
int ramfs_remove(unsigned n){
    if(!valid(n))return -2;
    if(n==1||nodes[n].refs)return -16;
    for(unsigned i=2;i<=RAMFS_NODES;i++)
        if(nodes[i].type&&nodes[i].parent==n)return -39;
    nodes[n]=(struct node){0};return 0;
}
int ramfs_clean(void){
    if(nodes[1].type!=VFS_DIR||nodes[1].refs)return 0;
    for(unsigned i=2;i<=RAMFS_NODES;i++)if(nodes[i].type||nodes[i].refs)return 0;
    return 1;
}

_Static_assert(sizeof(struct disk_node)==16428,"disk node layout");
static int disk_name(const char *s){
    unsigned i=0;
    for(;i<31&&s[i];i++){
        char c=s[i];
        if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return 0;
    }
    if(!i||i>VFS_NAME_MAX||(i==1&&s[0]=='.')||(i==2&&s[0]=='.'&&s[1]=='.'))return 0;
    for(;i<32;i++)if(s[i])return 0;
    return 1;
}
int ramfs_export(struct disk_node *out){
    for(unsigned n=1;n<=RAMFS_NODES;n++){
        const struct node *p=&nodes[n];struct disk_node *d=&out[n-1];
        if(p->refs)return 0;
        d->type=p->type;d->parent=p->parent;d->size=p->size;
        for(unsigned i=0;i<32;i++)d->name[i]=p->name[i];
        for(unsigned i=0;i<RAMFS_FILE_MAX;i++)d->data[i]=p->data[i];
    }
    return ramfs_snapshot_valid(out);
}
int ramfs_snapshot_valid(const struct disk_node *in){
    for(unsigned n=1;n<=RAMFS_NODES;n++){
        const struct disk_node *d=&in[n-1];
        if(n==1){
            if(d->type!=VFS_DIR||d->parent||d->size)return 0;
        }else if(d->type){
            if((d->type!=VFS_FILE&&d->type!=VFS_DIR)||!disk_name(d->name)||
               !d->parent||d->parent>RAMFS_NODES||in[d->parent-1].type!=VFS_DIR)return 0;
            for(unsigned j=2;j<n;j++)
                if(in[j-1].type&&in[j-1].parent==d->parent&&equal(in[j-1].name,d->name))return 0;
            unsigned parent=d->parent;
            for(unsigned depth=0;parent!=1;depth++){
                if(depth>=RAMFS_NODES||!parent||parent>RAMFS_NODES||in[parent-1].type!=VFS_DIR)return 0;
                parent=in[parent-1].parent;
            }
        }else if(d->parent||d->size)return 0;
        if(d->size>RAMFS_FILE_MAX||(d->type!=VFS_FILE&&d->size))return 0;
        if(n==1||!d->type)for(unsigned i=0;i<32;i++)if(d->name[i])return 0;
        for(unsigned i=d->size;i<RAMFS_FILE_MAX;i++)if(d->data[i])return 0;
    }
    return 1;
}
int ramfs_import(const struct disk_node *in){
    if(!ramfs_clean()||!ramfs_snapshot_valid(in))return 0;
    for(unsigned n=1;n<=RAMFS_NODES;n++){
        struct node *p=&nodes[n];const struct disk_node *d=&in[n-1];
        p->type=d->type;p->parent=d->parent;p->size=d->size;
        for(unsigned i=0;i<32;i++)p->name[i]=d->name[i];
        for(unsigned i=0;i<RAMFS_FILE_MAX;i++)p->data[i]=d->data[i];
    }
    return 1;
}
