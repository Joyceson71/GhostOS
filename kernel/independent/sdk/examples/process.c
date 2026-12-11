#include <ghost.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <unistd.h>
static void check(int ok){if(!ok)exit(1);}
int main(int argc,char **argv){
    check(argc==2&&getenv("MODE"));
    if(!strcmp(argv[1],"exec")){
        check(ghost_argument==77&&!strcmp(getenv("MODE"),"child")&&ghost_getuid()==1001);
        check(puts("GhostLibC exec argv env PASS")>=0);
        return 23;
    }
    struct ghost_startup launch={0};
    strcpy(launch.argv[0],"/tmp/sdkproc");
    launch.argc=2;launch.envc=1;
    strcpy(launch.env[0],"MODE=child");
    if(!strcmp(argv[1],"child")){
        check(ghost_argument==42&&!strcmp(getenv("MODE"),"child"));
        check(!ghost_setuid(1001));
        strcpy(launch.argv[1],"exec");launch.argument=77;
        ghost_exec(&launch);return 2;
    }
    check(!strcmp(argv[1],"parent")&&!strcmp(getenv("MODE"),"root"));
    strcpy(launch.argv[1],"child");launch.argument=42;
    launch.argc=7;check(ghost_spawn(&launch)==-1&&errno==EINVAL);
    launch.argc=2;memset(launch.argv[1],'A',64);check(ghost_spawn(&launch)==-1&&errno==EINVAL);
    strcpy(launch.argv[1],"child");
    launch.envc=2;strcpy(launch.env[1],"MODE=duplicate");check(ghost_spawn(&launch)==-1&&errno==EINVAL);
    launch.envc=1;
    long pid=ghost_spawn(&launch);check(pid>0);
    uint32_t status;check(ghost_wait((unsigned)pid,0,&status)==pid&&status==23);
    check(!strcmp(getenv("MODE"),"root")&&ghost_getuid()==1000);
    check(ghost_wait((unsigned)pid,0,&status)==-1);
    check(puts("GhostLibC spawn argv env PASS")>=0);
    return 0;
}
