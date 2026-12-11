#include "ramfs.h"
struct node {
    unsigned type,parent,refs,size;
    char name[VFS_NAME_MAX+1];
    uint8_t data[RAMFS_FILE_MAX];
};
static struct node nodes[RAMFS_NODES+1];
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
    for(unsigned i=2;i<=RAMFS_NODES;i++)
        if(nodes[i].type&&nodes[i].parent==parent&&equal(nodes[i].name,name))return (int)i;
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
