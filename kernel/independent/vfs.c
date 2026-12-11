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
static unsigned initialized,vfs_guard,ap_active;
static void vlock(void){
    while(__atomic_exchange_n(&vfs_guard,1,__ATOMIC_ACQUIRE))
        while(__atomic_load_n(&vfs_guard,__ATOMIC_RELAXED))__asm__ volatile("pause");
}
static void vunlock(void){__atomic_store_n(&vfs_guard,0,__ATOMIC_RELEASE);}

static void irq_off(void){
    uint64_t f;__asm__ volatile("pushfq; pop %0":"=r"(f));
    if(f&(1u<<9))user_test_fault();
}
int vfs_init(void){irq_off();if(initialized||!ramfs_init())return 0;initialized=1;return 1;}
static int vfs_clean_locked(void){return initialized&&ramfs_clean();}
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
static void vfs_finish_locked(struct process *p){
    irq_off();
    for(unsigned i=0;i<VFS_FDS;i++)if(p->fds[i].node)close_desc(&p->fds[i]);
}
static int64_t vfs_call_locked(struct process *p,uint64_t number,uint64_t a,uint64_t b,uint64_t c){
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
static int vfs_kmkdir_locked(const char *path){
    int n=kernel_node(path,VFS_DIR);return n<0?n:0;
}
static int vfs_kcreate_locked(const char *path,const uint8_t *bytes,unsigned size){
    if(size>RAMFS_FILE_MAX)return -27;
    int n=kernel_node(path,VFS_FILE);
    if(n<0)return n;
    int rc=fs.write((unsigned)n,0,bytes,size);
    if(rc!=(int)size){if(fs.remove((unsigned)n))user_test_fault();return rc<0?rc:-5;}
    return 0;
}
static int vfs_kread_locked(const char *path,uint8_t *bytes,unsigned capacity){
    int n=kernel_node(path,0);
    if(n<0)return n;
    int count=fs.read((unsigned)n,0,bytes,capacity);
    if(count<0)return count;
    uint8_t extra;
    if(fs.read((unsigned)n,(unsigned)count,&extra,1)>0)return -27;
    return count;
}
static int vfs_klist_locked(const char *path,unsigned *cursor,struct vfs_dirent *entry){
    int n=kernel_node(path,0);
    if(n<0)return n;
    unsigned next;
    int rc=fs.list((unsigned)n,*cursor,entry,&next);
    if(rc==1)*cursor=next;
    return rc;
}
static int vfs_kremove_locked(const char *path){
    int n=kernel_node(path,0);return n<0?n:fs.remove((unsigned)n);
}

int vfs_clean(void){vlock();int r=vfs_clean_locked();vunlock();return r;}
void vfs_finish(struct process *p){vlock();vfs_finish_locked(p);vunlock();}
int64_t vfs_call(struct process *p,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    vlock();int64_t r=ap_active?-16:vfs_call_locked(p,n,a,b,c);vunlock();return r;
}
int vfs_kmkdir(const char *p){vlock();int r=ap_active?-16:vfs_kmkdir_locked(p);vunlock();return r;}
int vfs_kcreate(const char *p,const uint8_t *b,unsigned n){vlock();int r=ap_active?-16:vfs_kcreate_locked(p,b,n);vunlock();return r;}
int vfs_kread(const char *p,uint8_t *b,unsigned n){vlock();int r=vfs_kread_locked(p,b,n);vunlock();return r;}
int vfs_klist(const char *p,unsigned *c,struct vfs_dirent *e){vlock();int r=vfs_klist_locked(p,c,e);vunlock();return r;}
int vfs_kremove(const char *p){vlock();int r=ap_active?-16:vfs_kremove_locked(p);vunlock();return r;}

#define OPEN_MAX 16u
#define PIPE_MAX 8u
#define PIPE_CAP 256u
struct open_file {unsigned refs,node,flags,offset,pipe;};
struct pipe {unsigned used,uid,readers,writers,head,len;char name[64];uint8_t data[PIPE_CAP];};
static struct open_file opens[OPEN_MAX];
static struct pipe pipes[PIPE_MAX];
static unsigned owners[RAMFS_NODES+1];
static int eq(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int tmp_path(const char *p){
    if(p[0]!='/'||p[1]!='t'||p[2]!='m'||p[3]!='p'||p[4]!='/'||!p[5])return 0;
    for(unsigned i=5;p[i];i++)if(p[i]=='/')return 0;
    return 1;
}
static int ap_access(struct process *p,uint64_t a,uint64_t n,int write){
    return user_access(p,a,n,write)||paging_vm_access(&p->space,a,n,write);
}
static int ap_path(struct process *p,uint64_t a,uint64_t n,char *out){
    if(!n||n>VFS_PATH_MAX)return -22;
    if(!ap_access(p,a,n,0))return -14;
    for(unsigned i=0;i<n;i++)out[i]=((volatile const char *)(uintptr_t)a)[i];
    out[n]=0;return path_validate(out,(unsigned)n);
}
static unsigned free_fd(struct ap_files *f){for(unsigned i=0;i<VFS_FDS;i++)if(!f->fd[i])return i;return VFS_FDS;}
static unsigned free_open(void){for(unsigned i=0;i<OPEN_MAX;i++)if(!opens[i].refs)return i;return OPEN_MAX;}
static unsigned find_pipe(const char *name){
    for(unsigned i=0;i<PIPE_MAX;i++)if(pipes[i].used&&pipes[i].name[0]&&eq(pipes[i].name,name))return i;
    return PIPE_MAX;
}
static unsigned free_pipe(void){for(unsigned i=0;i<PIPE_MAX;i++)if(!pipes[i].used)return i;return PIPE_MAX;}
static void pipe_gc(struct pipe *p){if(!p->name[0]&&!p->readers&&!p->writers)*p=(struct pipe){0};}
static void drop_open(unsigned i){
    struct open_file *o=&opens[i];
    if(!o->refs)user_test_fault();
    if(--o->refs)return;
    if(o->pipe){
        struct pipe *p=&pipes[o->pipe-1];
        if(o->flags&READ)p->readers--;
        if(o->flags&WRITE)p->writers--;
        pipe_gc(p);
    }else if(!fs.ref(o->node,-1))user_test_fault();
    *o=(struct open_file){0};
}
static void close_ap(struct ap_files *f,unsigned i){drop_open(f->fd[i]-1);f->fd[i]=0;}
static void attach(struct ap_files *f,unsigned fd,unsigned o,unsigned node,unsigned flags,unsigned pipe){
    opens[o]=(struct open_file){1,node,flags,0,pipe};
    f->fd[fd]=o+1;
    if(pipe){
        if(flags&READ)pipes[pipe-1].readers++;
        if(flags&WRITE)pipes[pipe-1].writers++;
    }else if(!fs.ref(node,1))user_test_fault();
}
int ap_vfs_begin(void){
    vlock();int ok=!ap_active;
    if(ok){for(unsigned i=0;i<=RAMFS_NODES;i++)owners[i]=0;ap_active=1;}
    vunlock();return ok;
}
int ap_vfs_end(void){
    vlock();int ok=ap_active;
    for(unsigned i=0;i<OPEN_MAX;i++)if(opens[i].refs)ok=0;
    for(unsigned i=0;i<PIPE_MAX;i++)if(pipes[i].readers||pipes[i].writers)ok=0;
    if(ok){for(unsigned i=0;i<PIPE_MAX;i++)pipes[i]=(struct pipe){0};ap_active=0;}
    vunlock();return ok;
}
int ap_vfs_inherit(struct ap_files *dst,const struct ap_files *src){
    vlock();*dst=*src;
    for(unsigned i=0;i<VFS_FDS;i++)if(dst->fd[i])opens[dst->fd[i]-1].refs++;
    vunlock();return 1;
}
void ap_vfs_finish(struct ap_files *f){
    vlock();for(unsigned i=0;i<VFS_FDS;i++)if(f->fd[i])close_ap(f,i);vunlock();
}
int ap_vfs_image(struct process *p,const struct ap_files *f,uint64_t a,uint64_t n,uint8_t *buf,unsigned cap){
    char path[64];int r=ap_path(p,a,n,path);if(r)return r;
    return ap_vfs_kimage(f,path,(unsigned)n,buf,cap);
}
int ap_vfs_kimage(const struct ap_files *f,const char *path,unsigned n,uint8_t *buf,unsigned cap){
    int r=path_validate(path,n);if(r)return r;
    vlock();
    if(find_pipe(path)!=PIPE_MAX)r=-8;
    else {
        int node=kernel_node(path,0);
        if(node<0)r=node;
        else if(owners[node]&&owners[node]!=f->uid)r=-13;
        else r=vfs_kread_locked(path,buf,cap);
    }
    vunlock();return r;
}
static int64_t ap_call(struct process *p,struct ap_files *f,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    if(!ap_active)return -19;
    if(n==70)return f->uid;
    if(n==71){if(a!=f->uid&&(f->uid!=1000||a!=1001))return -1;__atomic_store_n(&f->uid,(unsigned)a,__ATOMIC_RELEASE);return 0;}
    if(n==68){ /* anonymous pipe: packed write fd/read fd */
        unsigned r=free_fd(f),o=free_open(),pi=free_pipe();
        if(r==VFS_FDS||o==OPEN_MAX||pi==PIPE_MAX)return -24;
        unsigned w=r+1;while(w<VFS_FDS&&f->fd[w])w++;
        unsigned o2=o+1;while(o2<OPEN_MAX&&opens[o2].refs)o2++;
        if(w==VFS_FDS||o2==OPEN_MAX)return -24;
        pipes[pi]=(struct pipe){.used=1,.uid=f->uid};
        attach(f,r,o,0,READ,pi+1);attach(f,w,o2,0,WRITE,pi+1);
        return ((uint64_t)w<<32)|r;
    }
    if(n==12||n==19||n==69){
        char path[64],copy[64];int rc=ap_path(p,a,b,path);if(rc)return rc;
        for(unsigned j=0;j<=b;j++)copy[j]=path[j];
        unsigned pi=find_pipe(path);
        if(n==69){
            if(!tmp_path(path))return -13;
            if(pi!=PIPE_MAX||kernel_node(path,0)!=-2)return -17;
            pi=free_pipe();if(pi==PIPE_MAX)return -28;
            pipes[pi]=(struct pipe){.used=1,.uid=f->uid};
            for(unsigned j=0;j<=b;j++)pipes[pi].name[j]=path[j];
            return 0;
        }
        if(n==19){
            if(!tmp_path(path))return -13;
            if(pi!=PIPE_MAX){
                if(pipes[pi].uid!=f->uid)return -13;
                pipes[pi].name[0]=0;pipe_gc(&pipes[pi]);return 0;
            }
            int node=resolve(copy,0);
            if(node<0)return node;
            if(owners[node]!=f->uid)return -13;
            rc=fs.remove((unsigned)node);if(!rc)owners[node]=0;return rc;
        }
        if(!c||(c&~7ULL)||!(c&(READ|WRITE))||((c&CREATE)&&!(c&WRITE)))return -22;
        unsigned fd=free_fd(f),o=free_open();
        if(fd==VFS_FDS||o==OPEN_MAX)return -24;
        if(pi!=PIPE_MAX){
            if(c&CREATE)return -17;
            if(pipes[pi].uid!=f->uid)return -13;
            if(c!=READ&&c!=WRITE)return -22;
            attach(f,fd,o,0,(unsigned)c,pi+1);return fd;
        }
        if((c&(WRITE|CREATE))&&!tmp_path(path))return -13;
        int node=resolve(copy,(c&CREATE)?VFS_FILE:0);
        if(node<0)return node;
        if(c&CREATE)owners[node]=f->uid;
        if((owners[node]&&owners[node]!=f->uid)||((c&WRITE)&&owners[node]!=f->uid))return -13;
        if(fs.type((unsigned)node)!=VFS_FILE)return -21;
        attach(f,fd,o,(unsigned)node,(unsigned)c,0);return fd;
    }
    if(a>=VFS_FDS||!f->fd[a])return -9;
    struct open_file *o=&opens[f->fd[a]-1];
    if(n==13){close_ap(f,(unsigned)a);return 0;}
    if(n==20)return o->pipe?3:VFS_FILE;
    if(n==16){if(o->pipe)return -29;if(b>RAMFS_FILE_MAX)return -22;o->offset=(unsigned)b;return (int64_t)b;}
    if(n!=14&&n!=15&&n!=29)return -38;
    if(!(o->flags&(n==14?READ:WRITE)))return -9;
    if(c>VFS_IO_MAX)return -22;
    if(c&&!ap_access(p,b,c,n==14))return -14;
    if(!c&&n!=29)return 0;
    uint8_t buf[VFS_IO_MAX];int r;
    if(n!=14)for(unsigned i=0;i<c;i++)buf[i]=((volatile const uint8_t *)(uintptr_t)b)[i];
    if(o->pipe){
        struct pipe *q=&pipes[o->pipe-1];
        if(n==29)return -29;
        if(n==14){
            if(!q->len)return q->writers?-11:0;
            if(c>q->len)c=q->len;
            for(unsigned i=0;i<c;i++)buf[i]=q->data[(q->head+i)%PIPE_CAP];
            q->head=(q->head+(unsigned)c)%PIPE_CAP;q->len-=(unsigned)c;
        }else{
            if(!q->readers)return -32;
            if(c>PIPE_CAP-q->len)return -11;
            for(unsigned i=0;i<c;i++)q->data[(q->head+q->len+i)%PIPE_CAP]=buf[i];
            q->len+=(unsigned)c;
        }
        r=(int)c;
    }else if(n==14)r=fs.read(o->node,o->offset,buf,(unsigned)c);
    else if(n==15)r=fs.write(o->node,o->offset,buf,(unsigned)c);
    else r=fs.replace(o->node,buf,(unsigned)c);
    if(r>0&&n==14)for(int i=0;i<r;i++)((volatile uint8_t *)(uintptr_t)b)[i]=buf[i];
    if(!o->pipe){if(n==29&&r>=0)o->offset=(unsigned)r;else if(r>0)o->offset+=(unsigned)r;}
    return r;
}
int64_t ap_vfs_call(struct process *p,struct ap_files *f,uint64_t n,uint64_t a,uint64_t b,uint64_t c){
    vlock();int64_t r=ap_call(p,f,n,a,b,c);vunlock();return r;
}
