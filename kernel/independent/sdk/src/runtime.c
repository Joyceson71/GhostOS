#include <ghost.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int errno;
uint64_t ghost_argument;
static struct ghost_startup startup;
static char *args[GHOST_ARG_MAX+1],*envs[GHOST_ENV_MAX+1];
char **environ=envs;
extern int main(int,char **);
extern int __ghost_stdio_exit(void) __attribute__((weak));
long ghost_syscall(uint64_t n,uintptr_t a,uintptr_t b,uintptr_t c){
    register uint64_t ax __asm__("rax")=n;
    __asm__ volatile("int $0x80":"+a"(ax):"D"(a),"S"(b),"d"(c):"memory","cc");
    return (long)ax;
}
static long result(long r){if(r<0){errno=(int)-r;return -1;}return r;}
_Noreturn void exit(int code){
    if(__ghost_stdio_exit&&__ghost_stdio_exit()<0&&!code)code=1;
    ghost_syscall(2,(unsigned)code,0,0);for(;;)__asm__ volatile("ud2");
}
_Noreturn void abort(void){ghost_syscall(2,134,0,0);for(;;)__asm__ volatile("ud2");}
_Noreturn void __ghost_start(void){
    if(ghost_syscall(72,(uintptr_t)&startup,sizeof startup,0)<0)exit(126);
    ghost_argument=startup.argument;
    for(unsigned i=0;i<startup.argc;i++)args[i]=startup.argv[i];
    for(unsigned i=0;i<startup.envc;i++)envs[i]=startup.env[i];
    exit(main((int)startup.argc,args));
}
static int env_index(const char *name){
    size_t n=strlen(name);
    if(!n||n>=GHOST_STR_MAX||strchr(name,'='))return -1;
    for(unsigned i=0;i<startup.envc;i++)if(!strncmp(startup.env[i],name,n)&&startup.env[i][n]=='=')return (int)i;
    return -1;
}
char *getenv(const char *name){int i=env_index(name);return i<0?0:strchr(startup.env[i],'=')+1;}
int setenv(const char *name,const char *value,int overwrite){
    size_t n=strlen(name),v=strlen(value);
    if(!n||n>=GHOST_STR_MAX-1||v>=GHOST_STR_MAX-1-n||strchr(name,'=')){errno=EINVAL;return -1;}
    for(size_t j=0;j<n;j++){char c=name[j];if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'||(j&&c>='0'&&c<='9'))){errno=EINVAL;return -1;}}
    int i=env_index(name);if(i>=0&&!overwrite)return 0;
    if(i<0){if(startup.envc==GHOST_ENV_MAX){errno=ENOMEM;return -1;}i=(int)startup.envc++;envs[i]=startup.env[i];}
    char tmp[GHOST_STR_MAX];memcpy(tmp,name,n);tmp[n]='=';memcpy(tmp+n+1,value,v+1);memcpy(startup.env[i],tmp,n+v+2);return 0;
}
int unsetenv(const char *name){
    if(!*name||strchr(name,'=')){errno=EINVAL;return -1;}
    int i=env_index(name);if(i<0)return 0;
    for(unsigned j=(unsigned)i;j+1<startup.envc;j++)memcpy(startup.env[j],startup.env[j+1],GHOST_STR_MAX);
    envs[--startup.envc]=0;return 0;
}
int atoi(const char *s){while(*s==' '||(*s>=9&&*s<=13))s++;unsigned neg=*s=='-';if(*s=='+'||*s=='-')s++;unsigned n=0;while(*s>='0'&&*s<='9')n=n*10+(unsigned)(*s++-'0');return (int)(neg?0u-n:n);}
int open(const char *p,unsigned f){return (int)result(ghost_syscall(12,(uintptr_t)p,strlen(p),f));}
int close(int fd){return (int)result(ghost_syscall(13,fd,0,0));}
long read(int fd,void *buf,size_t n){
    unsigned char tmp[256];if(n>sizeof tmp)n=sizeof tmp;
    long r=result(ghost_syscall(14,fd,(uintptr_t)tmp,n));if(r>0)memcpy(buf,tmp,(size_t)r);return r;
}
long write(int fd,const void *buf,size_t n){
    unsigned char tmp[256];if(n>sizeof tmp)n=sizeof tmp;memcpy(tmp,buf,n);
    return result(ghost_syscall(15,fd,(uintptr_t)tmp,n));
}
long lseek(int fd,long off,int whence){if(whence!=SEEK_SET||off<0){errno=EINVAL;return -1;}return result(ghost_syscall(16,fd,(uintptr_t)off,0));}
int unlink(const char *p){return (int)result(ghost_syscall(19,(uintptr_t)p,strlen(p),0));}
int getpid(void){return (int)result(ghost_syscall(3,0,0,0));}
long ghost_spawn(const struct ghost_startup *s){return result(ghost_syscall(73,(uintptr_t)s,sizeof *s,0));}
long ghost_exec(const struct ghost_startup *s){return result(ghost_syscall(74,(uintptr_t)s,sizeof *s,0));}
long ghost_wait(unsigned pid,unsigned flags,uint32_t *status){
    long r=result(ghost_syscall(61,pid,flags,0));if(r<=0)return r;
    if(status)*status=(uint32_t)r;
    return (long)((uint64_t)r>>32);
}
int ghost_yield(void){return (int)result(ghost_syscall(65,0,0,0));}
int ghost_pipe(int f[2]){long r=result(ghost_syscall(68,0,0,0));if(r<0)return -1;f[0]=(int)r;f[1]=(int)((uint64_t)r>>32);return 0;}
int ghost_mkfifo(const char *p){return (int)result(ghost_syscall(69,(uintptr_t)p,strlen(p),0));}
int ghost_signal(unsigned p,unsigned s){return (int)result(ghost_syscall(62,p,s,0));}
int ghost_getuid(void){return (int)result(ghost_syscall(70,0,0,0));}
int ghost_setuid(unsigned u){return (int)result(ghost_syscall(71,u,0,0));}

long ghost_dlopen(const char *name){return result(ghost_syscall(GHOST_ABI_DLOPEN,(uintptr_t)name,strlen(name),0));}
void *ghost_dlsym(unsigned handle,const char *name){
    long r=result(ghost_syscall(GHOST_ABI_DLSYM,handle,(uintptr_t)name,strlen(name)));
    return r<0?0:(void *)(uintptr_t)r;
}

int ghost_mprotect(void *p,size_t pages,unsigned prot){return (int)result(ghost_syscall(GHOST_ABI_MPROTECT,(uintptr_t)p,pages,prot));}
void *ghost_map_file(const char *path){
    long r=result(ghost_syscall(GHOST_ABI_MAP_FILE,(uintptr_t)path,strlen(path),0));return r<0?0:(void *)(uintptr_t)r;
}
void *ghost_map_shared(size_t pages){
    long r=result(ghost_syscall(GHOST_ABI_MAP_SHARED,pages,0,0));return r<0?0:(void *)(uintptr_t)r;
}
long ghost_fork(void){return result(ghost_syscall(GHOST_ABI_FORK,0,0,0));}

void *ghost_map_file_lazy(const char *path){
    long r=result(ghost_syscall(GHOST_ABI_MAP_FILE_LAZY,(uintptr_t)path,strlen(path),0));return r<0?0:(void *)(uintptr_t)r;
}
void *ghost_named_map(const char *name,size_t pages){
    long r=result(ghost_syscall(GHOST_ABI_NAMED_MAP,(uintptr_t)name,strlen(name),pages));return r<0?0:(void *)(uintptr_t)r;
}
int ghost_named_unlink(const char *name){return (int)result(ghost_syscall(GHOST_ABI_NAMED_UNLINK,(uintptr_t)name,strlen(name),0));}
long ghost_memory_stat(unsigned which){return result(ghost_syscall(GHOST_ABI_MEMORY_STAT,which,0,0));}
