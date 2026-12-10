// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/bpf.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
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
static int child_test(void) {
    if(setgroups(0,NULL)||setgid(65534)||setuid(65534)||
       getuid()!=65534||geteuid()!=65534||getgid()!=65534)return 10;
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
    pid_t pid=fork();int status=0;
    if(pid<0)return 3;
    if(pid==0)_exit(child_test());
    if(waitpid(pid,&status,0)!=pid||!WIFEXITED(status)||WEXITSTATUS(status)){
        fprintf(stderr,"Guest child failed: status=%d\n",status);return 4;
    }
    printf("GHOST_POLICY_OK release=%s mode=%s\n",u.release,
           access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);reboot(RB_POWER_OFF);return 5;
}
