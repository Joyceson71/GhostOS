#include "vfs.h"
#include "ramfs.h"
#include "process.h"
#include "user.h"

/* VFS namespace/descriptor layer; RAMFS is the initial backend. */
struct fs_ops {
    int (*lookup)(unsigned,const char *);
    int (*create)(unsigned,const char *,unsigned);
    int (*type)(unsigned);
    int (*ref)(unsigned,int);
    int (*read)(unsigned,unsigned,uint8_t *,unsigned);
    int (*write)(unsigned,unsigned,const uint8_t *,unsigned);
    int (*replace)(unsigned,const uint8_t *,unsigned);
    int (*list)(unsigned,unsigned,struct vfs_dirent *,unsigned *);
    int (*remove)(unsigned);
};
static const struct fs_ops fs={ramfs_lookup,ramfs_create,ramfs_type,ramfs_ref,
    ramfs_read,ramfs_write,ramfs_replace,ramfs_list,ramfs_remove};
enum { READ=1, WRITE=2, CREATE=4 };
static unsigned initialized;
static void irq_off(void){
    uint64_t f;__asm__ volatile("pushfq; pop %0":"=r"(f));
    if(f&(1u<<9))user_test_fault();
}
int vfs_init(void){irq_off();if(initialized||!ramfs_init())return 0;initialized=1;return 1;}
int vfs_clean(void){return initialized&&ramfs_clean();}
static int name_char(char c){
    return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.';
}
/* Absolute canonical paths only. Validate ALL components before lookup/mutation. */
static int path_validate(const char *path,unsigned n){
    if(!n||n>VFS_PATH_MAX||path[0]!='/')return -22;
    if(n==1)return 0;
    unsigned start=1;
    for(unsigned i=1;i<=n;i++){
        if(i==n||path[i]=='/'){
            unsigned len=i-start;
            if(!len||len>VFS_NAME_MAX||(len==1&&path[start]=='.')||
               (len==2&&path[start]=='.'&&path[start+1]=='.'))return -22;
            start=i+1;
        }else if(!name_char(path[i]))return -22;
    }
    return 0;
}
static int path_copy(struct process *p,uint64_t addr,uint64_t n,char path[VFS_PATH_MAX+1]){
    if(!n||n>VFS_PATH_MAX)return -22;
    if(!user_access(p,addr,n,0))return -14;
    for(unsigned i=0;i<n;i++)path[i]=((const volatile char *)(uintptr_t)addr)[i];
    path[n]=0;
    return path_validate(path,(unsigned)n);
}
static int resolve(char *path,unsigned create_type){
    unsigned parent=1;
    if(!path[1])return create_type?-17:1;
    char *part=path+1;
    for(;;){
        char *end=part;while(*end&&*end!='/')end++;
        int last=*end==0;*end=0;
        int node=fs.lookup(parent,part);
        if(last){
            if(create_type)return fs.create(parent,part,create_type);
            return node;
        }
        if(node<0)return node;
        if(fs.type((unsigned)node)!=VFS_DIR)return -20;
        parent=(unsigned)node;part=end+1;
    }
}
static struct file_desc *descriptor(struct process *p,uint64_t fd){
    return fd<VFS_FDS&&p->fds[fd].node?&p->fds[fd]:0;
}
static void close_desc(struct file_desc *d){
    if(!fs.ref(d->node,-1))user_test_fault();
    *d=(struct file_desc){0};
}
void vfs_finish(struct process *p){
    irq_off();
    for(unsigned i=0;i<VFS_FDS;i++)if(p->fds[i].node)close_desc(&p->fds[i]);
}
int64_t vfs_call(struct process *p,uint64_t number,uint64_t a,uint64_t b,uint64_t c){
    irq_off();
    if(!initialized)return -19;
    if(number==12||number==17||number==19){
        char path[VFS_PATH_MAX+1];
        int rc=path_copy(p,a,b,path);
        if(rc)return rc;
        if(number==17){int n=resolve(path,VFS_DIR);return n<0?n:0;}
        if(number==19){int n=resolve(path,0);return n<0?n:fs.remove((unsigned)n);}
        if(!c||(c&~7ULL)||!(c&(READ|WRITE))||((c&CREATE)&&!(c&WRITE)))return -22;
        unsigned fd=0;while(fd<VFS_FDS&&p->fds[fd].node)fd++;
        if(fd==VFS_FDS)return -24;
        /* CREATE is exclusive in this experimental ABI. */
        int n=resolve(path,(c&CREATE)?VFS_FILE:0);
        if(n<0)return n;
        if(fs.type((unsigned)n)==VFS_DIR&&(c&WRITE))return -21;
        if(!fs.ref((unsigned)n,1))user_test_fault();
        p->fds[fd]=(struct file_desc){(unsigned)n,(unsigned)c,0};
        return fd;
    }
    struct file_desc *d=descriptor(p,a);
    if(!d)return -9;
    if(number==13){close_desc(d);return 0;}
    if(number==16){
        if(fs.type(d->node)!=VFS_FILE)return -29;
        if(b>RAMFS_FILE_MAX)return -22;
        d->offset=(unsigned)b;return (int64_t)b;
    }
    if(number==18){
        if(!(d->flags&READ))return -9;
        if(c!=sizeof(struct vfs_dirent))return -22;
        if(!user_access(p,b,c,1))return -14;
        struct vfs_dirent entry;unsigned next;
        int n=fs.list(d->node,d->offset,&entry,&next);
        if(n==1){
            for(unsigned i=0;i<sizeof entry;i++)((volatile uint8_t *)(uintptr_t)b)[i]=((uint8_t *)&entry)[i];
            d->offset=next;
        }
        return n;
    }
    if(number==20)return fs.type(d->node);
    if(number==29){
        if(!(d->flags&WRITE))return -9;
        if(c>VFS_IO_MAX)return -22;
        if(c&&!user_access(p,b,c,0))return -14;
        uint8_t buf[VFS_IO_MAX];
        for(unsigned i=0;i<c;i++)buf[i]=((const volatile uint8_t *)(uintptr_t)b)[i];
        int n=fs.replace(d->node,buf,(unsigned)c);
        if(n>=0)d->offset=(unsigned)n;
        return n;
    }
    if(number!=14&&number!=15)return -38;
    if(!(d->flags&(number==14?READ:WRITE)))return -9;
    if(c>VFS_IO_MAX)return -22;
    if(c&&!user_access(p,b,c,number==14))return -14;
    uint8_t buf[VFS_IO_MAX];
    int n;
    if(number==15){
        for(unsigned i=0;i<c;i++)buf[i]=((const volatile uint8_t *)(uintptr_t)b)[i];
        n=fs.write(d->node,d->offset,buf,(unsigned)c);
    }else{
        n=fs.read(d->node,d->offset,buf,(unsigned)c);
        if(n>0)for(int i=0;i<n;i++)((volatile uint8_t *)(uintptr_t)b)[i]=buf[i];
    }
    if(n>0)d->offset+=(unsigned)n;
    return n;
}

static int kernel_node(const char *path,unsigned create){
    irq_off();
    if(!initialized)return -19;
    char local[VFS_PATH_MAX+1];unsigned n=0;
    while(n<VFS_PATH_MAX&&path[n]){local[n]=path[n];n++;}
    if(path[n])return -22;
    local[n]=0;
    int err=path_validate(local,n);
    return err?err:resolve(local,create);
}
int vfs_kmkdir(const char *path){
    int n=kernel_node(path,VFS_DIR);return n<0?n:0;
}
int vfs_kcreate(const char *path,const uint8_t *bytes,unsigned size){
    if(size>RAMFS_FILE_MAX)return -27;
    int n=kernel_node(path,VFS_FILE);
    if(n<0)return n;
    int rc=fs.write((unsigned)n,0,bytes,size);
    if(rc!=(int)size){if(fs.remove((unsigned)n))user_test_fault();return rc<0?rc:-5;}
    return 0;
}
int vfs_kread(const char *path,uint8_t *bytes,unsigned capacity){
    int n=kernel_node(path,0);
    if(n<0)return n;
    int count=fs.read((unsigned)n,0,bytes,capacity);
    if(count<0)return count;
    uint8_t extra;
    if(fs.read((unsigned)n,(unsigned)count,&extra,1)>0)return -27;
    return count;
}
int vfs_klist(const char *path,unsigned *cursor,struct vfs_dirent *entry){
    int n=kernel_node(path,0);
    if(n<0)return n;
    unsigned next;
    int rc=fs.list((unsigned)n,*cursor,entry,&next);
    if(rc==1)*cursor=next;
    return rc;
}
int vfs_kremove(const char *path){
    int n=kernel_node(path,0);return n<0?n:fs.remove((unsigned)n);
}
