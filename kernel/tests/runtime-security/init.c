// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/bpf.h>
#include <linux/capability.h>
#include <linux/landlock.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <sched.h>
#include <signal.h>
#include <sys/ptrace.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include <sys/ipc.h>
#include <sys/msg.h>
#include <sys/sysmacros.h>
#include <stdlib.h>
#include <time.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#include <grp.h>

static int set_value(const char *path,const char *value) {
    int fd=open(path,O_WRONLY|O_CLOEXEC);
    if(fd<0)return 0;
    ssize_t n=write(fd,value,strlen(value));
    close(fd);
    return n==(ssize_t)strlen(value);
}
static int denied_write(const char *path) {
    int fd=open(path,O_WRONLY|O_CLOEXEC);
    if(fd>=0){close(fd);return 0;}
    return errno==EACCES||errno==EPERM;
}
static int value_is(const char *path,const char *expected) {
    char buf[128]={0};
    FILE *f=fopen(path,"r");
    if(!f)return 0;
    int ok=fgets(buf,sizeof(buf),f)!=NULL && strcmp(buf,expected)==0;
    fclose(f);
    return ok;
}
static int capability_test(void) {
    struct __user_cap_header_struct header={.version=_LINUX_CAPABILITY_VERSION_3,.pid=0};
    struct __user_cap_data_struct caps[2]={{0}};
    if(syscall(SYS_capget,&header,caps))return 0;
    for(size_t i=0;i<2;i++)
        if(caps[i].effective||caps[i].permitted||caps[i].inheritable)return 0;
    errno=0;
    if(setuid(0)!=-1||errno!=EPERM||geteuid()!=65534)return 0;
    return 1;
}
static int file_access(const char *path) {
    char c=0;
    int fd=open(path,O_RDWR|O_CLOEXEC);
    if(fd<0)return 0;
    int ok=read(fd,&c,1)==1 && c=='x' && lseek(fd,0,SEEK_SET)==0 && write(fd,"x",1)==1;
    close(fd);
    return ok;
}
static int landlock_test(void) {
    const char *allowed="/policy-allowed/file",*outside="/policy-outside/file";
    if(!file_access(allowed)||!file_access(outside))return 0;
    if(syscall(SYS_landlock_create_ruleset,NULL,0,LANDLOCK_CREATE_RULESET_VERSION)<1)return 0;
    struct landlock_ruleset_attr rules={.handled_access_fs=LANDLOCK_ACCESS_FS_READ_FILE|LANDLOCK_ACCESS_FS_WRITE_FILE};
    int rs=(int)syscall(SYS_landlock_create_ruleset,&rules,sizeof(rules),0);
    if(rs<0)return 0;
    int dir=open("/policy-allowed",O_PATH|O_CLOEXEC);
    if(dir<0){close(rs);return 0;}
    struct landlock_path_beneath_attr rule={.allowed_access=rules.handled_access_fs,.parent_fd=dir};
    int rc=(int)syscall(SYS_landlock_add_rule,rs,LANDLOCK_RULE_PATH_BENEATH,&rule,0);
    close(dir);
    if(rc||prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||syscall(SYS_landlock_restrict_self,rs,0)){
        close(rs);return 0;
    }
    close(rs);
    if(!file_access(allowed))return 0;
    for(int i=0;i<2;i++){
        errno=0;
        int fd=open(outside,(i?O_WRONLY:O_RDONLY)|O_CLOEXEC);
        if(fd>=0){close(fd);return 0;}
        if(errno!=EACCES)return 0;
    }
    return 1;
}
static int fixture(const char *dir,const char *path) {
    if(mkdir(dir,0755))return 0;
    int fd=open(path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0666);
    if(fd<0)return 0;
    int ok=write(fd,"x",1)==1 && fchmod(fd,0666)==0;
    close(fd);
    return ok;
}
/* The test target is a separate disposable guest process with a different UID. */
static int cross_uid_test(pid_t target) {
    if(target<=1)return 0;
    errno=0;
    if(kill(target,0)!=-1||errno!=EPERM)return 0;
    errno=0;
    if(ptrace(PTRACE_ATTACH,target,NULL,NULL)!=-1||errno!=EPERM)return 0;
    return 1;
}
/* A privileged child creates a private UTS namespace; the parent verifies
 * the hostname was not propagated to the original guest namespace. */
static int uts_child(void) {
    struct utsname u;
    struct stat before,after;
    if(stat("/proc/self/ns/uts",&before)||unshare(CLONE_NEWUTS)||
       stat("/proc/self/ns/uts",&after)||before.st_ino==after.st_ino||
       sethostname("ghost-isolation",15)||uname(&u)||
       strcmp(u.nodename,"ghost-isolation"))return 1;
    return 0;
}
static int uts_test(void) {
    struct utsname before,after;
    int status=0;
    if(uname(&before))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0)_exit(uts_child());
    return waitpid(pid,&status,0)==pid && WIFEXITED(status) &&
        WEXITSTATUS(status)==0 && uname(&after)==0 &&
        strcmp(before.nodename,after.nodename)==0;
}
static int child_ok(pid_t pid) {
    int status=0;
    return pid>0 && waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0;
}
static int pid_namespace_test(void) {
    pid_t outer=fork();
    if(outer<0)return 0;
    if(outer==0){
        if(unshare(CLONE_NEWPID))_exit(1);
        pid_t inner=fork();
        if(inner<0)_exit(2);
        if(inner==0){
            if(getpid()!=1||getppid()!=0)_exit(3);
            _exit(0);
        }
        _exit(child_ok(inner)?0:4);
    }
    return child_ok(outer);
}
static int mount_namespace_test(void) {
    const char *dir="/policy-mount",*file="/policy-mount/original";
    if(!fixture(dir,file))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        if(unshare(CLONE_NEWNS)||mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL)||
           mount("tmpfs",dir,"tmpfs",0,"size=1m"))_exit(1);
        errno=0;
        if(access(file,F_OK)!=-1||errno!=ENOENT)_exit(2);
        if(!fixture("/policy-mount/new","/policy-mount/new/file"))_exit(3);
        _exit(0);
    }
    if(!child_ok(pid)||access(file,F_OK))return 0;
    errno=0;
    return access("/policy-mount/new",F_OK)==-1 && errno==ENOENT;
}
/* Identical local TCP bind is rejected in the original namespace but
 * succeeds in a separate network namespace. No packets are transmitted. */
static int network_namespace_test(void) {
    int fd=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);
    if(fd<0)return 0;
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_ANY)};
    socklen_t len=sizeof(addr);
    if(bind(fd,(struct sockaddr *)&addr,sizeof(addr))||getsockname(fd,(struct sockaddr *)&addr,&len)||
       !addr.sin_port||listen(fd,1)){close(fd);return 0;}
    pid_t pid=fork();
    if(pid<0){close(fd);return 0;}
    if(pid==0){
        close(fd);
        int probe=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);
        if(probe<0)_exit(1);
        errno=0;
        if(bind(probe,(struct sockaddr *)&addr,sizeof(addr))!=-1||errno!=EADDRINUSE)_exit(2);
        close(probe);
        if(unshare(CLONE_NEWNET))_exit(3);
        probe=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);
        if(probe<0||bind(probe,(struct sockaddr *)&addr,sizeof(addr))||listen(probe,1))_exit(4);
        close(probe);
        _exit(0);
    }
    int ok=child_ok(pid);
    close(fd);
    return ok;
}
/* Same SysV IPC key in two namespaces must resolve to independent queues. */
static int ipc_namespace_test(void) {
    const key_t key=0x47484f53;
    struct { long type; char text[8]; } msg={.type=1,.text="parent"};
    int queue=msgget(key,IPC_CREAT|IPC_EXCL|0600);
    if(queue<0)return 0;
    if(msgsnd(queue,&msg,sizeof(msg.text),IPC_NOWAIT)){
        msgctl(queue,IPC_RMID,NULL);return 0;
    }
    pid_t pid=fork();
    if(pid==0){
        if(msgget(key,0)!=queue)_exit(1);
        struct stat before,after;
        if(stat("/proc/self/ns/ipc",&before)||unshare(CLONE_NEWIPC)||
           stat("/proc/self/ns/ipc",&after)||before.st_ino==after.st_ino)_exit(2);
        errno=0;
        if(msgget(key,0)!=-1||errno!=ENOENT)_exit(3);
        int local=msgget(key,IPC_CREAT|IPC_EXCL|0600);
        if(local<0)_exit(4);
        memcpy(msg.text,"child",6);
        if(msgsnd(local,&msg,sizeof(msg.text),IPC_NOWAIT))_exit(5);
        memset(msg.text,0,sizeof(msg.text));
        if(msgrcv(local,&msg,sizeof(msg.text),1,IPC_NOWAIT)!=(ssize_t)sizeof(msg.text)||
           strcmp(msg.text,"child")||msgctl(local,IPC_RMID,NULL))_exit(6);
        _exit(0);
    }
    int ok=child_ok(pid);
    memset(msg.text,0,sizeof(msg.text));
    int preserved=msgget(key,0)==queue &&
        msgrcv(queue,&msg,sizeof(msg.text),1,IPC_NOWAIT)==(ssize_t)sizeof(msg.text) &&
        strcmp(msg.text,"parent")==0;
    errno=0;
    int empty=msgrcv(queue,&msg,sizeof(msg.text),1,IPC_NOWAIT)==-1 && errno==ENOMSG;
    int removed=msgctl(queue,IPC_RMID,NULL)==0;
    return ok&&preserved&&empty&&removed;
}
/* Namespace-local root must not inherit authority over the outer guest. */
static int user_namespace_test(void) {
    const char *path="/policy-root-private";
    int fd=open(path,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600);
    if(fd<0)return 0;
    int made=write(fd,"r",1)==1 && fchmod(fd,0600)==0;
    close(fd);
    if(!made)return 0;
    struct utsname before,after;
    if(uname(&before))return 0;
    int ready[2],mapped[2];
    if(pipe(ready)||pipe(mapped))return 0;
    pid_t pid=fork();
    if(pid==0){
        close(ready[0]);close(mapped[1]);
        struct stat oldns,newns;
        if(setgroups(0,NULL)||setgid(65534)||setuid(65534)||
           !capability_test()||stat("/proc/self/ns/user",&oldns))_exit(1);
        errno=0;
        if(access(path,R_OK)!=-1||errno!=EACCES)_exit(2);
        if(unshare(CLONE_NEWUSER)) {perror("user namespace");_exit(3);}
        if(stat("/proc/self/ns/user",&newns)||oldns.st_ino==newns.st_ino)_exit(40);
        char signal_byte=0;
        if(write(ready[1],"x",1)!=1)_exit(41);
        close(ready[1]);
        if(read(mapped[0],&signal_byte,1)!=1||signal_byte!='x')_exit(42);
        close(mapped[0]);
        if(getuid()!=0||geteuid()!=0||getgid()!=0||getegid()!=0)_exit(44);
        struct __user_cap_header_struct header={.version=_LINUX_CAPABILITY_VERSION_3,.pid=0};
        struct __user_cap_data_struct caps[2]={{0}};
        if(syscall(SYS_capget,&header,caps)||
           !(caps[CAP_SYS_ADMIN/32].effective&(1U<<(CAP_SYS_ADMIN%32))))_exit(5);
        errno=0;
        int probe=open(path,O_RDONLY|O_CLOEXEC);
        if(probe>=0){close(probe);_exit(6);}
        if(errno!=EACCES||!denied_write("/proc/sys/kernel/kptr_restrict"))_exit(7);
        errno=0;
        if(kill(1,0)!=-1||errno!=EPERM)_exit(8);
        /* Namespace-local capability has a positive control. */
        struct utsname local;
        if(unshare(CLONE_NEWUTS)||sethostname("ghost-userns",12)||
           uname(&local)||strcmp(local.nodename,"ghost-userns"))_exit(9);
        _exit(0);
    }
    close(ready[1]);close(mapped[0]);
    char signal_byte=0,map_path[128];
    int configured=pid>0&&read(ready[0],&signal_byte,1)==1&&signal_byte=='x';
    close(ready[0]);
    if(configured){
        snprintf(map_path,sizeof(map_path),"/proc/%d/uid_map",pid);
        configured=set_value(map_path,"0 65534 1");
        snprintf(map_path,sizeof(map_path),"/proc/%d/setgroups",pid);
        configured=configured&&set_value(map_path,"deny");
        snprintf(map_path,sizeof(map_path),"/proc/%d/gid_map",pid);
        configured=configured&&set_value(map_path,"0 65534 1");
    }
    if(configured)configured=write(mapped[1],"x",1)==1;
    close(mapped[1]);
    int status=0;
    int ok=pid>0&&waitpid(pid,&status,0)==pid&&WIFEXITED(status)&&WEXITSTATUS(status)==0;
    if(!ok)fprintf(stderr,"User namespace worker status=%d\n",status);
    int unchanged=uname(&after)==0&&strcmp(before.nodename,after.nodename)==0;
    fd=open(path,O_RDONLY|O_CLOEXEC);
    char byte=0;
    int preserved=fd>=0&&read(fd,&byte,1)==1&&byte=='r';
    if(fd>=0)close(fd);
    int removed=unlink(path)==0;
    return configured&&ok&&unchanged&&preserved&&removed;
}
/* All resource limits apply to disposable cgroups inside the guest only. */
static int counter_positive(const char *path,const char *key) {
    FILE *f=fopen(path,"r");
    if(!f)return 0;
    char name[64];
    unsigned long long value;
    int ok=0;
    while(fscanf(f,"%63s %llu",name,&value)==2)
        if(strcmp(name,key)==0){ok=value>0;break;}
    fclose(f);
    return ok;
}
static int cgroup_setup(void) {
    return mkdir("/policy-cgroup",0755)==0 &&
        mount("none","/policy-cgroup","cgroup2",0,NULL)==0 &&
        set_value("/policy-cgroup/cgroup.subtree_control","+pids +cpu +memory +io") &&
        mkdir("/policy-cgroup/pids",0755)==0 &&
        mkdir("/policy-cgroup/cpu",0755)==0 &&
        mkdir("/policy-cgroup/memory",0755)==0 &&
        mkdir("/policy-cgroup/io",0755)==0;
}
static int pids_limit_test(void) {
    const char *group="/policy-cgroup/pids";
    if(!set_value("/policy-cgroup/pids/pids.max","1")||
       !value_is("/policy-cgroup/pids/pids.max","1\n"))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        if(!set_value("/policy-cgroup/pids/cgroup.procs","0")||
           !value_is("/policy-cgroup/pids/pids.current","1\n"))_exit(1);
        errno=0;
        pid_t extra=fork();
        if(extra==0)_exit(2);
        if(extra>0){waitpid(extra,NULL,0);_exit(3);}
        _exit(errno==EAGAIN?0:4);
    }
    return child_ok(pid) && counter_positive("/policy-cgroup/pids/pids.events","max") &&
        value_is("/policy-cgroup/pids/pids.current","0\n") && rmdir(group)==0;
}
static int cpu_limit_test(void) {
    if(!set_value("/policy-cgroup/cpu/cpu.max","20000 100000")||
       !value_is("/policy-cgroup/cpu/cpu.max","20000 100000\n"))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        struct timespec start,now;
        if(!set_value("/policy-cgroup/cpu/cgroup.procs","0")||
           clock_gettime(CLOCK_MONOTONIC,&start))_exit(1);
        do{
            if(clock_gettime(CLOCK_MONOTONIC,&now))_exit(2);
        }while((now.tv_sec-start.tv_sec)*1000000000LL+now.tv_nsec-start.tv_nsec<600000000LL);
        _exit(0);
    }
    return child_ok(pid) && counter_positive("/policy-cgroup/cpu/cpu.stat","nr_throttled") &&
        counter_positive("/policy-cgroup/cpu/cpu.stat","throttled_usec") &&
        rmdir("/policy-cgroup/cpu")==0;
}
static int memory_limit_test(void) {
    const size_t bytes=48u*1024u*1024u;
    if(!set_value("/policy-cgroup/memory/memory.max","25165824")||
       !value_is("/policy-cgroup/memory/memory.max","25165824\n")||
       !set_value("/policy-cgroup/memory/memory.swap.max","0")||
       !value_is("/policy-cgroup/memory/memory.swap.max","0\n"))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        if(!set_value("/policy-cgroup/memory/cgroup.procs","0"))_exit(1);
        volatile unsigned char *data=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(data==MAP_FAILED)_exit(2);
        for(size_t i=0;i<bytes;i+=4096)data[i]=1;
        _exit(3);
    }
    int status=0;
    return waitpid(pid,&status,0)==pid && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL &&
        counter_positive("/policy-cgroup/memory/memory.events","oom_kill") &&
        rmdir("/policy-cgroup/memory")==0;
}
/* Only the fresh, read-only virtio fixture attached by the QEMU runner. */
static int io_limit_test(void) {
    struct stat st;
    char dev[64],setting[128],line[512];
    if((mkdir("/dev",0755)&&errno!=EEXIST)||mount("devtmpfs","/dev","devtmpfs",0,NULL)||
       stat("/dev/vda",&st)||!S_ISBLK(st.st_mode)){perror("I/O fixture device");return 0;}
    if(!value_is("/sys/block/vda/ro","1\n")||
       !value_is("/sys/block/vda/size","32768\n")){fputs("I/O fixture identity failed\n",stderr);return 0;}
    snprintf(dev,sizeof(dev),"%u:%u",major(st.st_rdev),minor(st.st_rdev));
    snprintf(setting,sizeof(setting),"%s rbps=2097152",dev);
    if(!set_value("/policy-cgroup/io/io.max",setting)){perror("io.max");return 0;}
    FILE *f=fopen("/policy-cgroup/io/io.max","r");
    if(!f)return 0;
    int configured=0;
    while(fgets(line,sizeof(line),f))
        if(strncmp(line,dev,strlen(dev))==0 && line[strlen(dev)]==' ' &&
           strstr(line,"rbps=2097152 "))configured=1;
    fclose(f);
    if(!configured){fputs("I/O quota readback failed\n",stderr);return 0;}
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        if(!set_value("/policy-cgroup/io/cgroup.procs","0"))_exit(1);
        int fd=open("/dev/vda",O_RDONLY|O_DIRECT|O_CLOEXEC);
        void *buf=NULL;
        struct timespec start,end;
        if(fd<0||posix_memalign(&buf,4096,131072)||clock_gettime(CLOCK_MONOTONIC,&start))_exit(2);
        for(int i=0;i<32;i++)
            if(read(fd,buf,131072)!=131072)_exit(3);
        if(clock_gettime(CLOCK_MONOTONIC,&end))_exit(4);
        close(fd);free(buf);
        long long elapsed=(end.tv_sec-start.tv_sec)*1000000000LL+end.tv_nsec-start.tv_nsec;
        _exit(elapsed>=1000000000LL?0:5);
    }
    int status=0;
    if(waitpid(pid,&status,0)!=pid||!WIFEXITED(status)||WEXITSTATUS(status)){fprintf(stderr,"I/O child status=%d\n",status);return 0;}
    f=fopen("/policy-cgroup/io/io.stat","r");
    if(!f)return 0;
    int accounted=0;
    while(fgets(line,sizeof(line),f)){
        if(strncmp(line,dev,strlen(dev))||line[strlen(dev)]!=' ')continue;
        char *field=strstr(line," rbytes=");
        unsigned long long bytes=0;
        if(field && sscanf(field," rbytes=%llu",&bytes)==1 && bytes>=4194304)accounted=1;
    }
    fclose(f);
    return accounted && rmdir("/policy-cgroup/io")==0;
}
/* A service cannot lift its root-owned limits or migrate out after UID drop. */
static int cgroup_privilege_test(void) {
    const char *group="/policy-cgroup/guard";
    if(mkdir(group,0755)||
       !set_value("/policy-cgroup/guard/pids.max","1")||
       !set_value("/policy-cgroup/guard/cpu.max","20000 100000")||
       !set_value("/policy-cgroup/guard/memory.max","25165824"))return 0;
    pid_t pid=fork();
    if(pid<0)return 0;
    if(pid==0){
        if(!set_value("/policy-cgroup/guard/cgroup.procs","0")||
           setgroups(0,NULL)||setgid(65534)||setuid(65534)||
           !capability_test())_exit(1);
        if(!value_is("/proc/self/cgroup","0::/guard\n")||
           !value_is("/policy-cgroup/guard/pids.max","1\n"))_exit(2);
        const char *paths[]={
            "/policy-cgroup/guard/pids.max",
            "/policy-cgroup/guard/cpu.max",
            "/policy-cgroup/guard/memory.max",
            "/policy-cgroup/guard/io.max",
            "/policy-cgroup/cgroup.procs",
            "/policy-cgroup/guard/cgroup.procs",
            "/policy-cgroup/cgroup.subtree_control"
        };
        for(size_t i=0;i<sizeof(paths)/sizeof(paths[0]);i++)
            if(!denied_write(paths[i]))_exit(3);
        errno=0;
        if(mkdir("/policy-cgroup/guard/escape",0755)!=-1||
           (errno!=EACCES&&errno!=EPERM))_exit(4);
        errno=0;
        pid_t extra=fork();
        if(extra==0)_exit(5);
        if(extra>0){waitpid(extra,NULL,0);_exit(6);}
        _exit(errno==EAGAIN?0:7);
    }
    return child_ok(pid) &&
        value_is("/policy-cgroup/guard/pids.max","1\n") &&
        value_is("/policy-cgroup/guard/cpu.max","20000 100000\n") &&
        value_is("/policy-cgroup/guard/memory.max","25165824\n") &&
        counter_positive("/policy-cgroup/guard/pids.events","max") &&
        value_is("/policy-cgroup/guard/pids.current","0\n") &&
        rmdir(group)==0;
}
static int child_test(pid_t target) {
    if(setgroups(0,NULL)||setgid(65534)||setuid(65534)||
       getuid()!=65534||geteuid()!=65534||getgid()!=65534)return 10;
    if(!capability_test())return 18;
    puts("GHOST_POLICY_CAPS_DROPPED");fflush(stdout);
    if(!cross_uid_test(target))return 20;
    puts("GHOST_POLICY_CROSS_UID_DENIED");fflush(stdout);
    errno=0;
    if(unshare(CLONE_NEWUTS)!=-1||errno!=EPERM)return 21;
    puts("GHOST_POLICY_UNPRIV_UTS_DENIED");fflush(stdout);
    if(!denied_write("/proc/sys/kernel/kptr_restrict")||
       !denied_write("/proc/sys/kernel/dmesg_restrict")||
       !denied_write("/proc/sys/kernel/yama/ptrace_scope")||
       !denied_write("/proc/sys/kernel/unprivileged_bpf_disabled"))return 11;
    puts("GHOST_POLICY_SYSCTL_DENIED");fflush(stdout);
    union bpf_attr attr={.map_type=BPF_MAP_TYPE_ARRAY,.key_size=4,.value_size=4,.max_entries=1};
    errno=0;
    long fd=syscall(SYS_bpf,BPF_MAP_CREATE,&attr,sizeof(attr));
    if(fd>=0){close((int)fd);return 12;}
    if(errno!=EPERM)return 13;
    puts("GHOST_POLICY_BPF_DENIED");fflush(stdout);
    char log[32];
    errno=0;
    if(syscall(SYS_syslog,3,log,sizeof(log))!=-1||errno!=EPERM)return 14;
    puts("GHOST_POLICY_DMESG_DENIED");fflush(stdout);
    FILE *f=fopen("/proc/kallsyms","r");
    unsigned long long addr=1;
    if(!f||fscanf(f,"%llx",&addr)!=1||addr!=0)return 15;
    fclose(f);
    puts("GHOST_POLICY_KPTR_MASKED");fflush(stdout);
    if(!landlock_test())return 19;
    puts("GHOST_POLICY_LANDLOCK_ISOLATED");fflush(stdout);
    struct sock_filter filter[]={
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,arch)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,AUDIT_ARCH_X86_64,1,0),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_getppid,0,1),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EPERM),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)
    };
    struct sock_fprog program={.len=sizeof(filter)/sizeof(filter[0]),.filter=filter};
    if(syscall(SYS_getppid)<=0||prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||
       prctl(PR_GET_NO_NEW_PRIVS,0,0,0,0)!=1||
       prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&program))return 16;
    errno=0;
    if(syscall(SYS_getppid)!=-1||errno!=EPERM||syscall(SYS_getpid)<=0)return 17;
    puts("GHOST_POLICY_SECCOMP_DENIED");fflush(stdout);
    return 0;
}
int main(void) {
    struct utsname u;
    if(uname(&u)||strcmp(u.release,"7.3.7-arch1-1.2-ghostos")||
       mkdir("/proc",0755)||mkdir("/sys",0755)||
       mount("proc","/proc","proc",0,NULL)||mount("sysfs","/sys","sysfs",0,NULL))return 1;
    // Guest-only policy. Explicitly set and read back the three mutable restrictions.
    if(!set_value("/proc/sys/kernel/kptr_restrict","2")||
       !set_value("/proc/sys/kernel/dmesg_restrict","1")||
       !set_value("/proc/sys/kernel/yama/ptrace_scope","1")||
       !value_is("/proc/sys/kernel/kptr_restrict","2\n")||
       !value_is("/proc/sys/kernel/dmesg_restrict","1\n")||
       !value_is("/proc/sys/kernel/yama/ptrace_scope","1\n")||
       !value_is("/proc/sys/kernel/unprivileged_bpf_disabled","2\n")||
       !value_is("/sys/module/module/parameters/sig_enforce","Y\n"))return 2;
    if(!fixture("/policy-allowed","/policy-allowed/file")||
       !fixture("/policy-outside","/policy-outside/file"))return 6;
    if(!uts_test())return 7;
    puts("GHOST_POLICY_UTS_ISOLATED");fflush(stdout);
    if(!pid_namespace_test())return 25;
    puts("GHOST_POLICY_PID_ISOLATED");fflush(stdout);
    if(!mount_namespace_test())return 26;
    puts("GHOST_POLICY_MOUNT_ISOLATED");fflush(stdout);
    if(!network_namespace_test())return 27;
    puts("GHOST_POLICY_NET_ISOLATED");fflush(stdout);
    if(!ipc_namespace_test())return 35;
    puts("GHOST_POLICY_IPC_ISOLATED");fflush(stdout);
    if(!user_namespace_test())return 36;
    puts("GHOST_POLICY_USERNS_BOUNDARY");fflush(stdout);
    if(!cgroup_setup())return 28;
    if(!pids_limit_test())return 29;
    puts("GHOST_POLICY_CGROUP_PIDS");fflush(stdout);
    if(!cpu_limit_test())return 30;
    puts("GHOST_POLICY_CGROUP_CPU");fflush(stdout);
    if(!memory_limit_test())return 31;
    puts("GHOST_POLICY_CGROUP_MEMORY");fflush(stdout);
    if(!io_limit_test())return 33;
    puts("GHOST_POLICY_CGROUP_IO");fflush(stdout);
    if(!cgroup_privilege_test())return 34;
    puts("GHOST_POLICY_CGROUP_PRIVILEGE");fflush(stdout);
    if(umount("/policy-cgroup")||rmdir("/policy-cgroup"))return 32;
    int ready[2];
    if(pipe(ready))return 8;
    pid_t target=fork();
    if(target<0)return 9;
    if(target==0){
        close(ready[0]);
        if(setgroups(0,NULL)||setgid(65533)||setuid(65533)||
           write(ready[1],"x",1)!=1)_exit(22);
        close(ready[1]);
        for(;;)pause();
    }
    close(ready[1]);
    char byte=0;
    if(read(ready[0],&byte,1)!=1||byte!='x')return 23;
    close(ready[0]);
    pid_t pid=fork();int status=0;
    if(pid<0)return 3;
    if(pid==0)_exit(child_test(target));
    int ok=waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0;
    if(kill(target,SIGTERM)||waitpid(target,NULL,0)!=target)return 24;
    if(!ok){
        fprintf(stderr,"Guest child failed: status=%d\n",status);return 4;
    }
    printf("GHOST_POLICY_OK release=%s mode=%s\n",u.release,
           access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);reboot(RB_POWER_OFF);return 5;
}
